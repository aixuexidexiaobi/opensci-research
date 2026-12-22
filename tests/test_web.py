import json
import sqlite3
from contextlib import closing

import pymupdf
import pytest
from fastapi import HTTPException

from app import scholarly as s
from app.research import Research, self_citation
from app.web_api import pdf_hint


def work(doi='10.5555/a', ident='W1', source=s.OA):
    return s.paper('A study of collecting citations', doi, 2020, 'Journal',
                   ['Ada L.'], 10, source, oa_id=ident, author_ids=['A1'])


@pytest.mark.parametrize(('q', 'expected'), [
    ('https://doi.org/10.5555/AbC.1', '10.5555/abc.1'),
    ('doi: 10.5555/ABC(2001)', '10.5555/abc(2001)'),
    ('10.5555/abc).', '10.5555/abc'),
    ('10.5555/../x', ''),
    ('A paper title', ''),
])
def test_normalize(q, expected):
    assert s.parse_doi(q) == expected


def test_incoming_filter_and_pagination(monkeypatch):
    def lookup(source, url, **params):
        assert params['filter'] == 'cites:W1'
        assert params['page'] == 2
        return {'meta': {'count': 100}, 'results': [
            {'id': 'https://openalex.org/W2', 'title': 'New paper', 'doi': '10.5555/b'}]}
    monkeypatch.setattr(s, 'get_json', lookup)
    target = dict(work(), referenced_works=['W9'])
    papers, total, more = s.citing(target, s.OA, 2)
    assert (papers[0]['oa_id'], total, more) == ('W2', 100, False)


def test_semantic_citing_paper(monkeypatch):
    def lookup(source, url, **params):
        assert url.endswith('/DOI:10.5555/a/citations')
        assert params['offset'] == 50
        return {'data': [{'citingPaper': {'paperId': 'b', 'title': 'B'}}], 'next': 100}
    monkeypatch.setattr(s, 'get_json', lookup)
    rows, total, more = s.citing(work(), s.SS, 2)
    assert (rows[0]['ss_id'], total, more) == ('b', None, True)


def test_merge_ids_and_authors():
    first = work()
    same = work('10.5555/A', None, s.SS)
    other = work('10.5555/b', 'W2')
    result = s.unique([first, same, other])
    assert len(result) == 2 and first['sources'] == [s.OA, s.SS]
    assert len(s.unique([first, work('', 'W3')])) == 1
    assert self_citation(first, other) == 'id'
    assert self_citation(first, dict(other, author_ids=[])) == 'name'
    assert not self_citation(first, dict(other, author_ids=[], authors=[]))


def test_crossref_status():
    updated = {'DOI': '10.5555/notice', 'type': 'retraction', 'source': 'retraction-watch'}
    target = s.crossref({'DOI': '10.5555/a', 'updated-by': [updated]})
    assert target['retracted'] and target['notices'] == ['10.5555/notice']
    assert not s.crossref({'updated-by': [dict(updated, type='correction')]})['retracted']


def test_unpaywall_opt_in(monkeypatch):
    calls = []
    def lookup(source, url, **params):
        calls.append(params)
        return {'is_oa': True}
    monkeypatch.setattr(s, 'get_json', lookup)
    target = work(source=s.CR)
    s.check_doi(target, '')
    assert calls == []
    s.check_doi(target, 'test@example.org')
    assert target['free'] and calls == [{'email': 'test@example.org'}]
    assert 'test@example.org' not in json.dumps(target)


def test_pdf_excludes_references():
    with pymupdf.open() as doc:
        doc.set_metadata({'title': 'Title A'})
        doc.new_page().insert_text((80, 70), 'DOI: 10.5555/target\nReferences\n10.5555/wrong')
        doc.new_page().insert_text((80, 70), '10.5555/other')
        assert pdf_hint(doc.tobytes()) == {'title': 'Title A', 'dois': ['10.5555/target']}
    with pytest.raises(HTTPException):
        pdf_hint(b'invalid')


def test_cache_increment_and_failure(tmp_path, monkeypatch):
    db = tmp_path / 'web.sqlite3'
    lib = Research(db)
    monkeypatch.setattr(s, 'search', lambda _: ([work(source=s.CR)], []))
    result = lib.search('doi:10.5555/a')
    key = result['works'][0]['key']
    monkeypatch.setattr(s, 'search', lambda _: ([], ['offline']))
    assert lib.search('10.5555/a')['cached']
    assert lib.search('10.5555/a', True)['works'] == result['works']
    def fetch(target, source, page):
        return [work('10.5555/b', 'W2'), work('10.5555/' + str(page), 'W' + str(page+10))], 3, page == 1
    monkeypatch.setattr(s, 'citing', fetch)
    assert lib.report(key)['added'] == 2
    assert lib.report(key, 'next')['added'] == 1
    assert lib.report(key, 'refresh')['added'] == 0
    assert Research(db).report(key)['cached']
    assert lib.history()[0]['size'] == 3
    def down(*args):
        raise s.LookupFailure('offline')
    monkeypatch.setattr(s, 'citing', down)
    result = lib.report(key, 'next')
    assert result['warnings'] and result['cached'] and len(result['works']) == 3
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute('SELECT count(*) FROM reports').fetchone()[0] == 1


def test_fallback_when_primary_unavailable(tmp_path, monkeypatch):
    lib = Research(tmp_path / 'web.sqlite3')
    monkeypatch.setattr(s, 'search', lambda _: ([work(source=s.CR)], []))
    def fetch(target, source, page):
        if source == s.OA:
            raise s.LookupFailure('429')
        return [], None, False
    monkeypatch.setattr(s, 'citing', fetch)
    result = lib.report(lib.search('title')['works'][0]['key'])
    assert result['warnings'] == ['429'] and list(result['pages']) == [s.SS]


def test_pdf_without_metadata():
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((64, 70), 'A paper title without metadata', fontsize=18)
        page.insert_text((64, 105), 'Authors and affiliations', fontsize=10)
        assert pdf_hint(doc.tobytes()) == {'title': 'A paper title without metadata', 'dois': []}
    with pytest.raises(HTTPException):
        pdf_hint(b'%PDF-1.4 broken file')


def test_unavailable_is_not_zero(tmp_path, monkeypatch):
    lib = Research(tmp_path / 'web.sqlite3')
    monkeypatch.setattr(s, 'search', lambda _: ([work(source=s.CR)], []))
    def unavailable(*args):
        raise s.LookupFailure('offline')
    monkeypatch.setattr(s, 'citing', unavailable)
    result = lib.report(lib.search('query')['works'][0]['key'])
    assert not result['pages'] and not result['updated'] and not lib.history()
    assert result['warnings']
