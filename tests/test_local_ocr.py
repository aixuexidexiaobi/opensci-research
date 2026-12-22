"""OCR is local, opt-in and cannot replace a PDF's own text."""
import json
import sqlite3
from contextlib import closing

import pymupdf
import pytest
from fastapi import HTTPException

from app import academic, ocr, scholarly as api
from app.library import Collection, Edit, ScanPage, bibliography
from app.research import Research


@pytest.fixture
def scan(tmp_path):
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page().insert_text((40,60),'Original text from the publisher.')
        data=pdf.tobytes()
    shelf=Collection(tmp_path/'test.sqlite3')
    doc=shelf.import_pdf(data,'text.pdf')['doc']
    return shelf, doc['id'], data


def test_ocr_preserves_notes_and_original_bytes(scan, monkeypatch):
    shelf,key,raw=scan
    def recognize(data, number, lang):
        assert (data,number,lang)==(raw,1,'zh-CN')
        shelf.edit(Edit(id=key, note='edited while processing', page=2))
        return '研究结果表明，算法在数据集上表现良好。'
    monkeypatch.setattr(ocr,'read_page',recognize)
    result=shelf.scan(ScanPage(id=key,page=1,language='zh-CN'))
    doc,pages=Collection(shelf.path).get(key)
    assert pages[0]==result['text'] and doc['ocr']=={'1':'zh-CN'}
    assert shelf.pdf(key)==raw and doc['page']==2 and doc['note']=='edited while processing'
    assert academic.retrieve([(doc,pages)],'算法')[0]['ocr']
    assert academic.matrix([(doc,pages)])['columns'][0]['cells']['主要结果']['ocr']
    assert 'Original text' in pages[1]


@pytest.mark.parametrize('page,code',[(2,409),(3,400)])
def test_native_and_invalid_pages_not_processed(scan, monkeypatch, page, code):
    shelf,key,_=scan
    monkeypatch.setattr(ocr,'read_page',lambda *a: pytest.fail('unexpected OCR'))
    with pytest.raises(HTTPException) as exc:
        shelf.scan(ScanPage(id=key,page=page,language='en-US'))
    assert exc.value.status_code==code


def test_blank_retry_does_not_erase_existing_ocr(scan,monkeypatch):
    shelf,key,_=scan
    reply=iter(['Some useful text',''])
    monkeypatch.setattr(ocr,'read_page',lambda *a:next(reply))
    for lang in ['en-US','en-GB']:
        shelf.scan(ScanPage(id=key,page=1,language=lang))
    doc,pages=shelf.get(key)
    assert pages[0]=='Some useful text' and doc['ocr']['1']=='en-US'


def test_language_unavailable(monkeypatch):
    monkeypatch.setattr(ocr,'languages',lambda:[])
    with pytest.raises(HTTPException) as exc:
        ocr.read_page(b'',1,'en-US')
    assert exc.value.status_code==422


def test_chinese_ocr_spacing():
    assert ocr.clean_lines(['本 研 究 。','open science'])=='本研究。\nopen science'


def test_graph_repairs_missing_result(tmp_path,monkeypatch):
    db=tmp_path/'papers.sqlite3'
    Research(db)
    with closing(sqlite3.connect(db)) as conn,conn:
        conn.execute('INSERT INTO reports VALUES (?,?,?)',
                     ('a',0,json.dumps({'target':{'oa_id':'W100'}})))
    def fetch(source,url,**params):
        if 'filter' in params:
            return {'results':[dict(id='W1',title='First paper')]}
        if url.endswith('W2'):
            return dict(id='W2',title='Second paper')
        return {'referenced_works':['W1','W2']}
    monkeypatch.setattr(api,'get_json',fetch)
    result=bibliography(Collection(db),'a')
    assert [w['oa_id'] for w in result['works']]==['W1','W2']
    assert result['next'] is None
