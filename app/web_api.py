"""Single-origin API for the local web client."""
import re
from pathlib import Path

import pymupdf
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal

from .references import DOI_RE, REF_HEAD_RE
from .research import Research
from .scholarly import parse_doi

STATIC = Path(__file__).resolve().parent.parent / 'web' / 'dist'
PDF_LIMIT = 32 * 1024 * 1024


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    refresh: bool = False


class Report(BaseModel):
    key: str = Field(pattern='^[a-f0-9]{32}$')
    source: Literal['OpenAlex', 'Semantic Scholar'] = 'OpenAlex'
    action: Literal['open', 'refresh', 'next'] = 'open'
    email: str = Field(default='', max_length=254, pattern=r'^$|^[^\s@]+@[^\s@]+\.[^\s@]+$')


def pdf_hint(data):
    if b'%PDF-' not in data[:1024]:
        raise HTTPException(400, '文件不是有效的 PDF。')
    try:
        with pymupdf.open(stream=data, filetype='pdf') as doc:
            if doc.needs_pass:
                raise HTTPException(400, 'PDF 已加密，请直接输入题名或 DOI。')
            title = (doc.metadata.get('title') or '').strip()
            page = doc[0]
            text = REF_HEAD_RE.split(page.get_text(), maxsplit=1)[0]
            if not title and text.strip():
                blocks = page.get_text('dict', flags=pymupdf.TEXTFLAGS_TEXT)['blocks']
                lines = [(span['size'], span['text'].strip())
                         for block in blocks for line in block.get('lines', [])
                         for span in line['spans'] if span['text'].strip() in text and len(span['text'].strip()) > 5]
                if lines:
                    size = max(s for s, _ in lines)
                    title = ' '.join(t for s, t in lines if s == size and not DOI_RE.search(t))[:240] if size >= 12 else ''
            candidates = dict.fromkeys(parse_doi(d) for d in DOI_RE.findall(text))
            return {'title': title[:500], 'dois': [d for d in candidates if d][:5]}
    except (RuntimeError, ValueError, IndexError, pymupdf.FileDataError, pymupdf.EmptyFileError):
        raise HTTPException(400, '无法读取首页，请检查 PDF 或直接输入题名或 DOI。') from None


def create_app(db_path, host, stop):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    library = Research(db_path)

    @app.middleware('http')
    async def local_only(request: Request, call_next):
        headers = request.headers
        if (headers.get('host') != host or headers.get('origin', 'http://' + host) != 'http://' + host
                or (request.url.path.startswith('/api/') and headers.get('x-opensci') != 'web')):
            return JSONResponse({'detail': '仅允许本机网页访问。'}, 403)
        if request.method == 'POST':
            size = headers.get('content-length', '')
            limit = PDF_LIMIT if request.url.path == '/api/pdf' else 8192
            if not size.isdigit() or int(size) > limit:
                return JSONResponse({'detail': '请使用不超过 32 MB 的 PDF 或缩短输入内容。'}, 413)
        response = await call_next(request)
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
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
            return library.report(body.key, body.action, body.source, body.email)
        except KeyError as e:
            if e.args == (body.key,):
                raise HTTPException(404, '未找到该论文，请重新检索。') from None
            raise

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
