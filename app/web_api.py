"""Single-origin API for the local web client."""
import re
from pathlib import Path

from . import academic, library as shelf, reference_check
from .pdf_text import read_pdf
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal

from .research import Research, work_key
from .evidence import Evidence
from .stance import assess, with_hints
from .incoming import Unverified
from .scholarly import parse_doi

STATIC = Path(__file__).resolve().parent.parent / 'web' / 'dist'
PDF_LIMIT = 32 * 1024 * 1024


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    refresh: bool = False


class Report(BaseModel):
    key: str = Field(pattern='^[a-f0-9]{32}$')
    source: Literal['OpenAlex', 'Semantic Scholar', 'OpenAlex OA', 'Europe PMC'] = 'OpenAlex'
    action: Literal['open', 'refresh', 'next'] = 'open'
    email: str = Field(default='', max_length=254, pattern=r'^$|^[^\s@]+@[^\s@]+\.[^\s@]+$')


class Pair(BaseModel):
    key: str = Field(pattern='^[a-f0-9]{32}$')
    citing: str = Field(pattern='^[a-f0-9]{32}$')
    retry: bool = False


class Item(Pair):
    cid: str = Field(pattern='^[a-f0-9]{24}$')


class Review(Item):
    stance: Literal['support', 'contrast', 'mention', 'uncertain', '']
    reason: str = Field(default='', max_length=500)


class Analysis(Item):
    provider: Literal['ollama', 'deepseek', 'openai']
    model: str = Field(default='', max_length=120)
    secret: str = Field(default='', max_length=600)
    consent: bool = False


def pdf_hint(data):
    try:
        doc = read_pdf(data, first_only=True)
        return {'title': doc['title'], 'dois': doc['dois']}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


def create_app(db_path, host, stop):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    library = Research(db_path)
    evidence = Evidence(db_path)
    collection = shelf.Collection(db_path)
    app.include_router(shelf.routes(collection))
    app.include_router(academic.routes(collection))
    app.include_router(reference_check.router)

    @app.middleware('http')
    async def local_only(request: Request, call_next):
        headers = request.headers
        if (headers.get('host') != host or headers.get('origin', 'http://' + host) != 'http://' + host
                or (request.url.path.startswith('/api/') and headers.get('x-opensci') != 'web')):
            return JSONResponse({'detail': '仅允许本机网页访问。'}, 403)
        if request.method == 'POST':
            size = headers.get('content-length', '')
            limit = PDF_LIMIT if request.url.path in ('/api/pdf','/api/library/import','/api/references/parse','/api/extract/pdf') else 262144
            if not size.isdigit() or int(size) > limit:
                return JSONResponse({'detail': '请使用不超过 32 MB 的 PDF 或缩短输入内容。'}, 413)
        response = await call_next(request)
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; "
            "base-uri 'none'; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'wasm-unsafe-eval'")
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/api/search')
    def search(body: Search):
        query = body.query.strip()
        if not query or (re.match(r'^(?:https?://|doi:|10\.\d{4,9}/)', query, re.I) and not parse_doi(query)):
            raise HTTPException(400, '请检查题名或 DOI。链接仅支持 doi.org。')
        return library.search(query, body.refresh)

    @app.post('/api/report')
    def report(body: Report):
        try:
            result = library.report(body.key, body.action, body.source, body.email)
            saved = evidence.records(body.key)
            for work in result['works']:
                work['key'] = work_key(work)
                work['evidence'] = with_hints(saved.get(work['key']))
                work['has_pdf'] = bool(work.pop('pdf', None))
            return result
        except KeyError as e:
            if e.args == (body.key,):
                raise HTTPException(404, '未找到该论文，请重新检索。') from None
            raise

    @app.post('/api/extract')
    def extract(body: Pair):
        try:
            return with_hints(evidence.extract(body.key, body.citing, body.retry))
        except KeyError:
            raise HTTPException(404, '该施引论文未收录，请重新打开报告。') from None

    @app.post('/api/extract/pdf')
    async def local_pdf(request: Request, key: str, citing: str, doc_id: str = ''):
        from starlette.concurrency import run_in_threadpool
        if not all(re.fullmatch('[a-f0-9]{32}', value) for value in (key, citing, doc_id or key)):
            raise HTTPException(400, '请从施引论文列表中选择记录。')
        try:
            raw = await run_in_threadpool(collection.pdf, doc_id) if doc_id else await request.body()
            recognized = {}
            if doc_id:
                doc, pages = await run_in_threadpool(collection.get, doc_id)
                recognized = {n:pages[int(n)-1] for n in doc.get('ocr', {})}
            record = await run_in_threadpool(evidence.local_pdf, key, citing, raw, doc_id, recognized)
            return with_hints(record)
        except Unverified as e:
            raise HTTPException(422, str(e)) from None
        except KeyError:
            raise HTTPException(404, '该施引论文未收录，请重新打开报告。') from None

    @app.post('/api/review')
    def review(body: Review):
        try:
            value = dict(stance=body.stance, reason=body.reason.strip()) if body.stance else None
            return with_hints(evidence.annotate(body.key, body.citing, body.cid, 'manual', value))
        except KeyError:
            raise HTTPException(404, '引文已变动，请重新打开报告。') from None

    @app.post('/api/analyze')
    def analyze(body: Analysis):
        try:
            a, b = evidence.pair(body.key, body.citing)
            ctx = evidence.find(evidence.read(body.key, body.citing), body.cid)
            value = assess(a, b, ctx, body.provider, body.model, body.secret, body.consent)
            return with_hints(evidence.annotate(body.key, body.citing, body.cid, 'ai', value))
        except PermissionError:
            raise HTTPException(403, '需要先确认使用云端分析。') from None
        except (KeyError, ValueError, TypeError, AttributeError):
            raise HTTPException(422, '未取得有效分析或证据与原文不符，已保留原记录。') from None
        except (RuntimeError, OSError):
            msg = '请确认本机 Ollama 已启动并安装对应模型。' if body.provider == 'ollama' else '请检查模型、网络、密钥及额度。'
            raise HTTPException(502, '模型请求失败。' + msg) from None

    @app.post('/api/history')
    def history():
        return library.history()

    @app.post('/api/pdf')
    async def pdf(request: Request):
        return pdf_hint(await request.body())

    @app.post('/api/quit')
    def quit_app():
        stop()
        return {'ok': True}

    app.mount('/', StaticFiles(directory=STATIC, html=True), name='web')
    return app
