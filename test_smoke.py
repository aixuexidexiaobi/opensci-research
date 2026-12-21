"""无需启动 GUI 的核心逻辑冒烟测试。"""
from app.references import extract_dois, extract_reference_candidates


def test_doi_extraction():
    got = extract_dois('doi: 10.1234/ABC.2024 and https://doi.org/10.5678/xyz-1.')
    assert got == ['10.1234/abc.2024', '10.5678/xyz-1']


def test_reference_candidates():
    pages = [
        'Main text mentions a prior study.',
        'References\n[1] Smith, J. A complete paper title. Journal of Tests, 2024. DOI: 10.5555/test.2024'
    ]
    refs = extract_reference_candidates(pages)
    assert len(refs) == 1
    assert refs[0].doi == '10.5555/test.2024'

if __name__ == '__main__':
    test_doi_extraction()
    test_reference_candidates()
    print('核心逻辑冒烟测试通过。')


def test_citation_marker_parser():
    from app.citation_analysis import _expand_numbers, _classify
    assert _expand_numbers('1, 3-5; 7') == [1, 3, 4, 5, 7]
    label, confidence, reason = _classify('However, this method is inconsistent with prior results [2].')
    assert label.startswith('Contrasting') and confidence > 0 and reason
    label, confidence, reason = _classify('These results support the previous findings [1].')
    assert label.startswith('Supporting')


def test_citation_context_mapping():
    import app.citation_analysis as ca
    original_pages, original_refs, original_save = ca.get_pages, ca.get_references, ca.replace_citation_contexts
    saved = {}
    ca.get_pages = lambda _pid: [{'page_number': 2, 'page_text': 'Earlier work supports this controller design [1]. However, the prior method is inconsistent with our results [2].'}]
    ca.get_references = lambda _pid: [
        {'raw_text': '[1] First reference. Journal, 2022.', 'doi': ''},
        {'raw_text': '[2] Second reference. Journal, 2023.', 'doi': ''},
    ]
    ca.replace_citation_contexts = lambda pid, items: saved.update(paper_id=pid, items=items)
    try:
        got = ca.analyze_paper_citations(7)
        assert len(got) == 2
        assert got[0].reference_number == 1 and got[0].page_number == 2
        assert got[0].stance.startswith('Supporting')
        assert got[1].stance.startswith('Contrasting')
        assert saved['paper_id'] == 7 and len(saved['items']) == 2
    finally:
        ca.get_pages, ca.get_references, ca.replace_citation_contexts = original_pages, original_refs, original_save


def test_database_citation_persistence():
    import tempfile
    from pathlib import Path
    import app.db as db
    old_path = db.DB_PATH
    with tempfile.TemporaryDirectory() as folder:
        db.DB_PATH = Path(folder) / 'test.sqlite3'
        try:
            db.initialize()
            pid, inserted = db.add_paper({'title':'Test Paper','path':str(Path(folder)/'paper.pdf')})
            assert inserted and pid
            payload = [{'reference_number':1,'reference_text':'[1] Example reference','page_number':3,
                'marker':'[1]','context':'This supports the method [1].','stance':'Supporting（支持候选）',
                'confidence':0.68,'reason':'test'}]
            db.replace_citation_contexts(pid, payload)
            rows = db.get_citation_contexts(pid)
            assert len(rows) == 1 and rows[0]['page_number'] == 3
            db.replace_citation_contexts(pid, [])
            assert len(db.get_citation_contexts(pid)) == 0
        finally:
            db.DB_PATH = old_path


def test_crossref_doi_cache():
    import tempfile, json
    from pathlib import Path
    import app.db as db
    import app.metadata_lookup as lookup
    old_path, old_open = db.DB_PATH, lookup.urllib.request.urlopen
    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self):
            return json.dumps({'message': {'DOI':'10.1234/example','title':['Example Paper'],
                'author':[{'given':'Ada','family':'Lovelace'}], 'container-title':['Test Journal'],
                'type':'journal-article','publisher':'Test Publisher'}}).encode()
    with tempfile.TemporaryDirectory() as folder:
        db.DB_PATH = Path(folder) / 'crossref.sqlite3'
        db.initialize()
        lookup.urllib.request.urlopen = lambda *args, **kwargs: FakeResponse()
        try:
            data = lookup.verify_doi('10.1234/example')
            assert data['status'] == 'verified' and data['title'] == 'Example Paper'
            lookup.urllib.request.urlopen = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError('cache should be used'))
            cached = lookup.verify_doi('10.1234/example')
            assert cached['authors'] == ['Ada Lovelace']
        finally:
            db.DB_PATH, lookup.urllib.request.urlopen = old_path, old_open


def test_citation_gui_rendering(monkeypatch):
    from types import SimpleNamespace
    from app import main_window as ui
    from app.citation_analysis import CitationContext
    item = CitationContext(1, 'Test reference', 3, '[1]', 'Evidence [1].', 'Supporting', 0.68, 'test')
    monkeypatch.setattr(ui, 'analyze_paper_citations', lambda pid: [item])
    def unexpected_error(*args):
        raise AssertionError(args[-1])
    monkeypatch.setattr(ui.QMessageBox, 'information', unexpected_error)
    output = []
    window = SimpleNamespace(
        _selected_paper=lambda: {'id': 1, 'title': 'Test'},
        citation_result=SimpleNamespace(setPlainText=output.append),
        statusBar=lambda: SimpleNamespace(showMessage=lambda *args: None))
    window._render_citations = lambda paper, rows: ui.MainWindow._render_citations(window, paper, rows)
    ui.MainWindow.analyze_citations(window)
    assert 'Evidence [1].' in output[0] and '68%' in output[0]


def test_windows_key_storage(tmp_path, monkeypatch):
    import sys
    import json
    import uuid
    import pytest
    if sys.platform != 'win32':
        pytest.skip('Windows Credential Manager')
    from app import ai_provider as api
    path = tmp_path / 'settings.json'
    monkeypatch.setattr(api, 'CONFIG_PATH', path)
    monkeypatch.setattr(api, 'CREDENTIAL_PREFIX', 'OpenSciResearch-test-' + uuid.uuid4().hex + '/', raising=False)
    sample = uuid.uuid4().hex
    path.write_text(json.dumps({'openai_key': sample, 'provider': 'openai'}), encoding='utf-8')
    try:
        assert api.load_config()['openai_key'] == sample
        assert sample not in path.read_text(encoding='utf-8')
        assert api.load_config()['openai_key'] == sample
        api.save_config({'provider': 'deepseek', 'deepseek_key': sample, 'openai_key': ''})
        assert json.loads(path.read_text(encoding='utf-8')) == {'provider': 'deepseek'}
        assert api.load_config()['deepseek_key'] == sample
        assert not api.load_config()['openai_key']
    finally:
        api.save_config({'openai_key': '', 'deepseek_key': ''})
    assert not api.load_config()['deepseek_key']


def test_pdf_import(tmp_path, monkeypatch):
    import pymupdf as fitz
    from app import db
    from app.pdf_import import import_pdf
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'library.db')
    path = tmp_path / 'example.pdf'
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), 'Title. DOI: 10.1234/sample')
        doc.new_page().insert_text((72, 72), 'References\n[1] Smith. Example publication, 2024.')
        doc.save(path)
    title, pages, chars, refs, doi, inserted = import_pdf(path)
    assert (title, pages, refs, doi, inserted) == ('example', 2, 1, '10.1234/sample', True)
    assert chars > 0 and not import_pdf(path)[-1]


def test_citations_stop_at_bibliography(monkeypatch):
    from app import citation_analysis as ca
    pages = [
        {'page_number': 1, 'page_text': 'The data support the claim [1].\nReferences\n[1] Doe, 2024.'},
        {'page_number': 2, 'page_text': '[2] Another example reference, 2025.'},
    ]
    monkeypatch.setattr(ca, 'get_pages', lambda pid: pages)
    monkeypatch.setattr(ca, 'get_references', lambda pid: [{'raw_text': 'Doe'}, {'raw_text': 'Other'}])
    monkeypatch.setattr(ca, 'replace_citation_contexts', lambda pid, items: None)
    got = ca.analyze_paper_citations(1)
    assert [(r.page_number, r.reference_number) for r in got] == [(1, 1)]
    assert got[0].context == 'The data support the claim [1].'
