"""Offline regression checks for the web workspace. No account or real library required."""
import json
from io import BytesIO
from zipfile import ZipFile

import pymupdf
import pytest
from fastapi import HTTPException

from app import academic, library, reference_check, scholarly
from app.library import Collection, Edit
from app.pdf_text import clean_page


@pytest.fixture
def shelf(tmp_path):
    return Collection(tmp_path / 'shelf.sqlite3')


@pytest.fixture
def pdf():
    with pymupdf.open() as book:
        book.set_metadata({'title':'Literature test', 'author':'Test author'})
        book.new_page().insert_text((60, 70), 'We propose a benchmark algorithm.\n10.1234/abcd')
        book.new_page().insert_text((60, 70), 'Results improved accuracy.\nReferences\n[1] Author. 2020. 10.5678/efgh')
        return book.tobytes()


def endpoint(router, name):
    return next(route.endpoint for route in router.routes if route.path == '/api/' + name)


def test_import_preserves_original_and_duplicate_edits(shelf, pdf):
    doc = shelf.import_pdf(pdf, 'original.pdf')['doc']
    assert doc['candidates'] == ['10.1234/abcd']
    assert doc['count'] == 2 and doc['author'] == 'Test author'
    api = library.routes(shelf)
    endpoint(api, 'library/project')(library.Project(name='实验'))
    saved = shelf.edit(Edit(id=doc['id'], page=2, project='实验', starred=True, note='原文',
                            marks=[dict(page=2, text='Results', rects=[[0.1, 0.2, 0.3, 0.1]])]))
    assert Collection(shelf.path).index()['docs'] == [saved]
    assert shelf.import_pdf(pdf, 'renamed.pdf') == dict(doc=saved, duplicated=True)
    assert endpoint(api, 'library/file')(library.DocId(id=doc['id'])).body == pdf


def test_attach_pdf_keeps_metadata(shelf, pdf):
    paper = dict(key='a'*32, title='Confirmed', doi='10.1234/abcd', year='2020', author='A')
    doc = shelf.add(paper)['doc']
    assert shelf.add(paper)['duplicated']
    attached = shelf.import_pdf(pdf, 'x.pdf', attach=doc['id'])['doc']
    assert attached['title'] == 'Confirmed' and attached['count'] == 2
    with pytest.raises(HTTPException):
        shelf.import_pdf(pdf, 'y.pdf', attach='b'*32)


@pytest.mark.parametrize('bad', [{'page':3}, {'project':'missing'}, {'title':' '}, {'doi':'bad'}])
def test_invalid_edit_is_atomic(shelf, pdf, bad):
    doc = shelf.import_pdf(pdf, 'x.pdf')['doc']
    with pytest.raises(HTTPException):
        shelf.edit(Edit(id=doc['id'], **bad))
    assert shelf.get(doc['id'])[0] == doc


def test_invalid_pdf_and_line_numbers(shelf):
    with pytest.raises(HTTPException):
        shelf.import_pdf(b'not a document', 'x.pdf')
    assert shelf.index()['docs'] == []
    assert clean_page('a1\nb2\nc3\nd4\ne5\n2020') == 'a\nb\nc\nd\ne\n2020'


def test_matrix_excel_includes_evidence_not_formulas(shelf, pdf):
    first = shelf.import_pdf(pdf, 'x.pdf')['doc']
    second = shelf.add(dict(key='b'*32, title='=1+2', doi='', author='', year=''))['doc']
    sel = academic.Selection(ids=[first['id'], second['id']])
    api = academic.routes(shelf)
    matrix = endpoint(api, 'matrix')(sel)['columns']
    assert matrix[0]['cells']['主要结果']['page'] == 2
    assert matrix[1]['cells'] == {}
    data = endpoint(api, 'matrix/export')(sel).body
    with ZipFile(BytesIO(data)) as z:
        assert z.testzip() is None
        assert b'<f>' not in z.read('xl/worksheets/sheet1.xml')
        assert '第 2 页'.encode() in z.read('xl/sharedStrings.xml')


def test_question_sources_and_history(shelf, pdf):
    doc = shelf.import_pdf(pdf, 'x.pdf')['doc']
    api = academic.routes(shelf)
    body = academic.Question(ids=[doc['id']], question='accuracy')
    result = endpoint(api, 'ask')(body)
    assert result['sources'][0]['page'] == 2
    assert endpoint(api, 'conversations')() == [result]
    assert 'secret' not in result
    with pytest.raises(HTTPException):
        academic.retrieve([shelf.get(doc['id'])], 'summary', page=1, selection='never present')


def test_remote_consent_and_quotes(monkeypatch):
    body = academic.Question(ids=['x'], question='why', provider='openai')
    sources = [dict(text='We confirm the earlier result.')]
    with pytest.raises(HTTPException) as exc:
        academic.answer(body, sources)
    assert exc.value.status_code == 403
    body.provider = 'ollama'
    item = dict(n=1, quote='We confirm', answer='支持')
    monkeypatch.setattr(academic.ai_provider, 'ask', lambda *a, **kw: json.dumps([item]))
    assert '支持 [1]' in academic.answer(body, sources)
    for n, quote in [(0,'We confirm'), (True,'We confirm'), (1,'Made up')]:
        item.update(n=n, quote=quote)
        with pytest.raises(HTTPException) as exc:
            academic.answer(body, sources)
        assert exc.value.status_code == 422


def test_pdf_docx_paste_references(pdf):
    parse = reference_check.references
    assert parse(reference_check.manuscript(pdf), True) == ['[1] Author. 2020. 10.5678/efgh']
    doc = BytesIO()
    with ZipFile(doc, 'w') as archive:
        archive.writestr('word/document.xml', '<w:document xmlns:w="urn:word">'
            '<w:p><w:t>参考文献</w:t></w:p><w:p><w:t>[1] A</w:t></w:p>'
            '<w:p><w:t>[2] B</w:t></w:p></w:document>')
    assert parse(reference_check.manuscript(doc.getvalue()), True) == ['[1] A','[2] B']
    assert parse('A\nB') == ['A', 'B']
    with pytest.raises(ValueError):
        parse('no references heading', True)
    with pytest.raises(ValueError):
        reference_check.manuscript(b'invalid')


def test_reference_status_notice_and_mismatch(monkeypatch):
    doi = '10.1234/example'
    item = dict(DOI=doi, title=['Example study'], published={'date-parts':[[2020]]})

    def get(source, url, **kwargs):
        if source == scholarly.CR:
            return {'message':item}
        return dict(id='W1',doi=doi,title='Example study',publication_year=2020)
    monkeypatch.setattr(scholarly,'get_json', get)
    assert reference_check.verify(doi)['status'] == '已核对'
    assert reference_check.verify('1999 ' + doi)['status'] == '信息不符'
    item['updated-by'] = [{'type':'retraction','DOI':'10.1234/notice'}]
    result = reference_check.verify(doi)
    assert result['status'] == '已撤稿' and result['notices'] == ['10.1234/notice']


def test_ambiguous_title_is_not_a_verified_match(monkeypatch):
    title = 'A study of several alternative methods'
    items = [{'title':[title], 'DOI':doi} for doi in ('10.1234/one','10.1234/two')]
    monkeypatch.setattr(scholarly, 'get_json', lambda *a, **kw: {'message':{'items':items}})
    assert reference_check.verify(title)['status'] == '未匹配'


def test_pdf_production_code_as_metadata():
    with pymupdf.open() as doc:
        doc.set_metadata({'title':'PRINT_123-A'})
        doc.new_page().insert_text((60,80), 'The actual paper title', fontsize=18)
        assert library.read_pdf(doc.tobytes())['title'] == 'The actual paper title'


def test_reject_highlight_outside_pdf(shelf, pdf):
    doc = shelf.import_pdf(pdf, 'x.pdf')['doc']
    with pytest.raises(HTTPException):
        shelf.edit(Edit(id=doc['id'], marks=[dict(page=3,text='quote',rects=[[0,0,.1,.2]])]))
