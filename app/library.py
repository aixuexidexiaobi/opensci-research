"""Local library. PDF bytes never need a browser-visible filesystem path."""
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import ocr
from .pdf_text import read_pdf
from .research import encode, stamp, work_key
from .scholarly import parse_doi


class DocId(BaseModel):
    id: str = Field(pattern='^[a-f0-9]{32}$')


class ScanPage(DocId):
    page: int = Field(ge=1, le=350)
    language: str = Field(min_length=2, max_length=48)


class Highlight(BaseModel):
    page: int = Field(ge=1, le=350)
    text: str = Field(min_length=1, max_length=2000)
    rects: list[tuple[float, float, float, float]] = Field(min_length=1, max_length=80)


class Edit(DocId):
    title: str | None = Field(default=None,max_length=500)
    author: str | None = Field(default=None,max_length=500)
    year: str | None = Field(default=None,max_length=12)
    doi: str | None = Field(default=None,max_length=300)
    project: str | None = Field(default=None,max_length=80)
    tags: str | None = Field(default=None,max_length=400)
    note: str | None = Field(default=None,max_length=24000)
    starred: bool | None = None
    page: int | None = Field(default=None,ge=1)
    marks: list[Highlight] | None = Field(default=None,max_length=500)


class Collection:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS documents(
                    id TEXT PRIMARY KEY, digest TEXT UNIQUE, info TEXT NOT NULL, pages TEXT, pdf BLOB);
                CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS conversations(
                    row INTEGER PRIMARY KEY, result TEXT NOT NULL);
            """)

    def connect(self):
        return sqlite3.connect(self.path,timeout=10)

    def index(self):
        with closing(self.connect()) as db:
            rows = db.execute('SELECT info FROM documents ORDER BY rowid DESC')
            return {'docs':[json.loads(row[0]) for row in rows],
                    'projects':[row[0] for row in db.execute('SELECT name FROM projects ORDER BY rowid')]}

    def get(self, key):
        with closing(self.connect()) as db:
            row = db.execute('SELECT info,pages FROM documents WHERE id=?',(key,)).fetchone()
        if not row:
            raise HTTPException(404,'本机文献库没有该文献。')
        return json.loads(row[0]), json.loads(row[1] or '[]')

    def pdf(self, doc_id):
        with closing(self.connect()) as db:
            row=db.execute('SELECT pdf FROM documents WHERE id=?',(doc_id,)).fetchone()
        if not row or not row[0]:
            raise HTTPException(404,'此记录尚未附加 PDF。')
        return row[0]

    def import_pdf(self, raw, filename, project='', attach=''):
        try:
            doc = read_pdf(raw)
        except ValueError as e:
            raise HTTPException(400,str(e)) from None
        meta = dict(title=doc['title'] or Path(filename).stem[:500] or '未命名文献',
                    author=doc['author'],year='',doi='',candidates=doc['dois'])
        return self.add(meta,project,raw,doc['pages'],attach)

    def add(self, meta, project='', raw=None, pages=None, attach=''):
        digest = hashlib.sha256(raw).hexdigest() if raw else None
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if project and not db.execute('SELECT 1 FROM projects WHERE name=?',(project,)).fetchone():
                raise HTTPException(400,'项目不存在。')
            if digest:
                row = db.execute('SELECT info FROM documents WHERE digest=?',(digest,)).fetchone()
                if row:
                    if attach and json.loads(row[0])['id'] != attach:
                        raise HTTPException(409,'此 PDF 已在文献库中，请在原记录上编辑。')
                    return dict(doc=json.loads(row[0]),duplicated=True)
            if attach:
                row = db.execute('SELECT info FROM documents WHERE id=? AND pdf IS NULL',(attach,)).fetchone()
                if not row:
                    raise HTTPException(409,'无法附加到此记录。')
                info = json.loads(row[0])
                info.update(count=len(pages),candidates=meta['candidates'])
                db.execute('UPDATE documents SET info=?,digest=?,pdf=?,pages=? WHERE id=?',
                           (encode(info),digest,raw,encode(pages),attach))
                return dict(doc=info,duplicated=False)
            if not raw:
                for row in db.execute('SELECT info FROM documents'):
                    other = json.loads(row[0])
                    if (other.get('key') == meta['key'] or meta['doi'] and meta['doi'] == other['doi']):
                        return dict(doc=other,duplicated=True)
            info = dict(meta,id=uuid.uuid4().hex,added=stamp(),project=project,tags='',note='',
                        starred=False,page=1,last=0,marks=[],count=len(pages or []))
            db.execute('INSERT INTO documents VALUES (?,?,?,?,?)',
                       (info['id'],digest,encode(info),encode(pages or []),raw))
            return dict(doc=info,duplicated=False)

    def scan(self, body):
        doc, pages = self.get(body.id)
        n = body.page
        if n > len(pages):
            raise HTTPException(400,'页码超出范围。')
        if pages[n-1].strip() and str(n) not in doc.get('ocr', {}):
            raise HTTPException(409,'此页有原生文本，已保留原文。')
        text = ocr.read_page(self.pdf(body.id), n, body.language)
        if not text:
            return {'text':''}
        # A long OCR job can overlap note edits and page changes. Re-read under the write lock.
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            current = db.execute('SELECT info,pages FROM documents WHERE id=?',(body.id,)).fetchone()
            info, pages = map(json.loads, current)
            pages[n-1] = text
            info.setdefault('ocr', {})[str(n)] = body.language
            db.execute('UPDATE documents SET info=?,pages=? WHERE id=?',(encode(info),encode(pages),body.id))
        return {'text':text}

    def edit(self, change):
        updates=change.model_dump(mode='json',exclude_none=True,exclude={'id'})
        if 'title' in updates and not updates['title'].strip():
            raise HTTPException(400,'文献题名不能为空。')
        if updates.get('doi'):
            updates['doi']=parse_doi(updates['doi'])
            if not updates['doi']:
                raise HTTPException(400,'请核对 DOI。')
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT info FROM documents WHERE id=?',(change.id,)).fetchone()
            if not row:
                raise HTTPException(404,'未找到文献。')
            info = json.loads(row[0])
            if change.marks and any(mark.page > info['count'] for mark in change.marks):
                raise HTTPException(400,'高亮页码超出范围。')
            if change.page is not None:
                if change.page > info['count']:
                    raise HTTPException(400,'页码超出范围。')
                updates['last']=stamp()
            if change.project and not db.execute('SELECT 1 FROM projects WHERE name=?',(change.project,)).fetchone():
                raise HTTPException(400,'项目不存在。')
            info.update(updates)
            db.execute('UPDATE documents SET info=? WHERE id=?',(encode(info),change.id))
            return info


class Project(BaseModel):
    name: str = Field(min_length=1,max_length=80)


class SaveWork(BaseModel):
    key: str = Field(pattern='^[a-f0-9]{32}$')
    report: str = ''
    project: str = ''


def routes(library):
    router = APIRouter(prefix='/api/library')

    @router.post('/list')
    def index():
        return library.index()

    @router.post('/project')
    def project(body: Project):
        name = body.name.strip()
        if not name:
            raise HTTPException(400,'请输入项目名称。')
        with closing(library.connect()) as db, db:
            db.execute('INSERT OR IGNORE INTO projects VALUES (?)',(name,))
        return library.index()

    @router.post('/import')
    async def upload(request:Request, name:str='',project:str='',attach:str=''):
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(library.import_pdf,await request.body(),name,project,attach)

    @router.post('/collect')
    def collect(body: SaveWork):
        with closing(library.connect()) as db:
            row=db.execute('SELECT paper FROM targets WHERE id=?',(body.key,)).fetchone()
            w=json.loads(row[0]) if row else None
            if not w and body.report:
                row=db.execute('SELECT result FROM reports WHERE id=?',(body.report,)).fetchone()
                if row:
                    w=next((x for x in json.loads(row[0])['works'] if work_key(x)==body.key),None)
        if not w:
            raise HTTPException(404,'请重新检索该论文。')
        meta=dict(title=w['title'],author=', '.join(w['authors'])[:500],doi=w['doi'],
                  year=str(w['year'] or ''),key=body.key,candidates=[])
        return library.add(meta,body.project)

    @router.post('/edit')
    def edit(change: Edit):
        return library.edit(change)

    @router.post('/ocr/languages')
    def languages():
        return ocr.languages()

    @router.post('/ocr')
    def scan(body: ScanPage):
        return library.scan(body)

    @router.post('/content')
    def content(body: DocId):
        _,pages=library.get(body.id)
        return pages

    @router.post('/file')
    def file(body: DocId):
        return Response(library.pdf(body.id),media_type='application/pdf')

    @router.post('/references')
    def outgoing(body: Target):
        return bibliography(library,body.key,body.offset)

    return router

class Target(BaseModel):
    offset: int = Field(default=0,ge=0)
    key: str = Field(pattern='^[a-f0-9]{32}$')


def bibliography(library, key, offset=0):
    with closing(library.connect()) as db:
        row=db.execute('SELECT result FROM reports WHERE id=?',(key,)).fetchone()
    if not row:
        raise HTTPException(404,'请先查询目标论文的引用关系。')
    target=json.loads(row[0])['target']
    from . import scholarly as api
    oa=target.get('oa_id')
    if not oa and target['doi']:
        from urllib.parse import quote
        oa='https://doi.org/'+quote(target['doi'],safe='/()')
    if not oa:
        raise HTTPException(422,'缺少目标论文的 OpenAlex 标识。')
    try:
        author=api.get_json(api.OA,api.OPEN+'/'+oa,select='id,referenced_works')
        ids=[s.split('/')[-1] for s in author.get('referenced_works') or [] if re.fullmatch(r'W[0-9]+',s.split('/')[-1])]
        ids=list(dict.fromkeys(ids))
        batch=ids[offset:offset+50]
        if not batch:
            return dict(total=len(ids),works=[],next=None)
        results=api.get_json(api.OA,api.OPEN,filter='openalex_id:'+'|'.join(batch),per_page=50,select=api.FIELDS)
        papers_by_id={w['id'].split('/')[-1]:api.openalex(w) for w in results['results']}
        # Some works are available by ID but absent from the batched search.
        missing=[k for k in batch if k not in papers_by_id]
        if len(missing)<=3:
            for wid in missing:
                try:
                    item=api.get_json(api.OA,api.OPEN+'/'+wid,select=api.FIELDS)
                    if item.get('id','').split('/')[-1]==wid:
                        papers_by_id[wid]=api.openalex(item)
                except api.LookupFailure:
                    pass
        papers=[papers_by_id[k] for k in batch if k in papers_by_id]
        for w in papers:
            w['key']=work_key(w)
            w.pop('pdf',None)
        return dict(total=len(ids),works=papers,next=offset+50 if offset+50<len(ids) else None)
    except api.LookupFailure as exc:
        raise HTTPException(502,str(exc)) from None
