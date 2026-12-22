"""Reference checks against public metadata and publisher/Retraction Watch notices."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import re
from urllib.parse import quote
from zipfile import ZipFile

from defusedxml import ElementTree
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import scholarly as api
from .incoming import compact
from .pdf_text import read_pdf
from .references import DOI_RE, REF_HEAD_RE

router = APIRouter(prefix='/api/references')


def manuscript(raw):
    if b'%PDF-' in raw[:1024]:
        return '\n'.join(read_pdf(raw)['pages'])
    try:
        with ZipFile(BytesIO(raw)) as archive:
            with archive.open('word/document.xml') as file:
                xml=file.read(16_000_001)
            if len(xml)>16_000_000:
                raise ValueError()
            doc=ElementTree.fromstring(xml)
            return '\n'.join(''.join(t.text or '' for t in p.iter() if t.tag.endswith('}t'))
                             for p in doc.iter() if p.tag.endswith('}p'))
    except Exception:
        raise ValueError('请选择可读取的 PDF 或 DOCX。') from None


def references(text, file=False):
    sections=REF_HEAD_RE.split(text,maxsplit=1)
    if file and len(sections)==1:
        raise ValueError('未识别到参考文献标题，请直接粘贴文末列表。')
    body=sections[-1]
    pattern=r'(?m)^\s*(?=\[\d+\]|\d+[.)]\s)'
    parts=re.split(pattern,body)
    if len(parts)<2:
        parts=body.splitlines()
    return [re.sub(r'\s+',' ',p).strip()[:1800] for p in parts if p.strip()][:300]


def verify(text):
    found=DOI_RE.search(text)
    doi=api.parse_doi(found[0]) if found else ''
    messages=[]
    if not doi:
        try:
            items=api.get_json(api.CR,api.CROSS,**{'query.bibliographic':text,'rows':3})['message']['items']
            matches=set()
            for entry in items:
                w=api.crossref(entry)
                title=compact(w['title'])
                if len(title)>=16 and title in compact(text) and w['doi']:
                    matches.add(w['doi'])
            if len(matches)==1:
                doi=matches.pop()
        except api.LookupFailure as e:
            messages.append(str(e))
    if not doi:
        return dict(status='未匹配',doi='',reason=' '.join(messages) or '缺少 DOI，未找到唯一的完整题名。')
    path=quote(doi,safe='/()')
    def crossref():
        return api.crossref(api.get_json(api.CR,api.CROSS+'/'+path)['message'])
    def openalex():
        return api.openalex(api.get_json(api.OA,api.OPEN+'/https://doi.org/'+path,select=api.FIELDS))
    records=[]
    with ThreadPoolExecutor(2) as pool:
        for future in [pool.submit(crossref),pool.submit(openalex)]:
            try:
                rec=future.result()
                if rec['doi']==doi:
                    records.append(rec)
            except api.LookupFailure as exc:
                messages.append(str(exc))
    if not records:
        return dict(status='未匹配',doi=doi,reason=' '.join(messages) or '数据库未返回对应 DOI。')
    item=records[0]
    years=set(str(w['year']) for w in records if w.get('year'))
    typed=set(re.findall(r'\b(?:19|20)\d{2}\b',DOI_RE.sub('',text)))
    title=compact(item['title'])
    cited=compact(DOI_RE.sub('',text))
    mismatch=bool(typed and years and not typed & years)
    wrong_title=(len(cited)>=25 and len(title)>12 and not any(compact(w['title']) in cited for w in records))
    if any(w.get('retracted') for w in records):
        status,reason='已撤稿','来源标记撤稿或撤回，请查阅通知。'
    elif mismatch or wrong_title:
        status,reason='信息不符','年份与元数据不同，请复核。' if mismatch else '未找到一致的完整题名，可能存在缩写或版本差异。'
    else:
        status,reason='已核对','已匹配 DOI。当前查询来源未给出撤稿标记。'
    return dict(status=status,doi=doi,title=item['title'],year=item['year'],
                sources=[w['sources'][0] for w in records],notices=item.get('notices',[]),
                reason=' '.join([reason,*messages]))


class Ref(BaseModel):
    text: str = Field(min_length=1,max_length=1800)


@router.post('/parse')
async def parse(request: Request):
    raw=await request.body()
    try:
        file=request.headers.get('content-type')!='text/plain'
        text=await run_in_threadpool(manuscript,raw) if file else raw.decode()
        entries=references(text,file)
        if not entries:
            raise ValueError('没有可检查的条目。')
        return entries
    except ValueError as e:
        raise HTTPException(400,str(e)) from None


@router.post('/check')
def check(body: Ref):
    return verify(body.text)
