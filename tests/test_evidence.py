import json

import pymupdf
import pytest

from app import fulltext, scholarly, stance
from app.evidence import Evidence
from app.incoming import Unverified, pdf_contexts, xml_contexts
from app.research import Research, work_key


TARGET = dict(doi='10.5555/study', title='A longitudinal study of optimization', sources=['Crossref'], authors=[])
CITING = dict(doi='10.5555/citing', title='Comparison of two optimization methods', authors=[], year=2020)
XML = b'''<article><front><article-meta>
<article-id pub-id-type="doi">10.5555/citing</article-id>
</article-meta></front><body><sec><title>Discussion</title>
<p>Alpha. Beta. Gamma. Delta. Prior work [<xref ref-type="bibr" rid="b2">2</xref>] was replicated. Epsilon. Zeta. Eta. Theta.</p>
<p>Another result [<xref ref-type="bibr" rid="b1">1</xref>-<xref ref-type="bibr" rid="b4">4</xref>] was reported.</p>
<ref-list><ref id="b2"><label>2.</label><mixed-citation>Study. doi: 10.5555/study</mixed-citation></ref></ref-list>
</sec></body></article>'''


def pdf(text, refs):
    with pymupdf.open() as doc:
        doc.set_metadata({'title': CITING['title']})
        doc.new_page().insert_text((50, 60), text)
        doc.new_page().insert_text((50, 60), 'References\n' + refs)
        return doc.tobytes()


def test_xml_cross_reference_and_group():
    rows = xml_contexts(XML, TARGET, CITING)
    assert len(rows) == 2
    first = rows[0]
    assert first['section'] == 'Discussion' and first['paragraph'] == 1
    assert first['before'] == ['Beta.', 'Gamma.', 'Delta.']
    assert first['after'] == ['Epsilon.', 'Zeta.', 'Eta.']
    assert first['sentence'] == 'Prior work [2] was replicated.'
    assert not first['grouped'] and rows[1]['grouped'] and rows[1]['marker'] == '1-4'
    assert 'page' not in first
    assert xml_contexts(XML.replace(b'10.5555/study', b'10.5555/different'), TARGET, CITING) == []


def test_citing_identity_required():
    with pytest.raises(Unverified):
        xml_contexts(XML, CITING, TARGET)
    with pytest.raises(Unverified):
        pdf_contexts(pdf('Some paper [1].', '[1] Citation'), TARGET, TARGET)


def test_numeric_citations_exclude_bibliography():
    refs = '[4] First paper.\n[5] A longitudinal study of optimization.\n[6] Other paper [5].'
    rows = pdf_contexts(pdf('First [3-7]. Later [4, 5]. Finally [4]-[6].', refs), TARGET, CITING)
    assert [(r['page'], r['marker']) for r in rows] == [(1, '[3-7]'), (1, '[4, 5]'), (1, '[4]-[6]')]
    assert all(r['grouped'] for r in rows)
    assert not pdf_contexts(pdf('Other [6].', refs), TARGET, CITING)


def test_author_year_disambiguation():
    refs = 'Sun, J., Feng, B., and Xu, W. (2004). Other study.\nSun, J., Xu, W., and Feng, B. (2004). A longitudinal study of optimization.'
    text = 'Sun et al. (2004) studied it. Sun, Xu, et al., 2004 improved it.'
    result = pdf_contexts(pdf(text, refs), TARGET, CITING)
    assert len(result) == 1 and 'Xu' in result[0]['marker']


@pytest.mark.parametrize('address', ['http://arxiv.org/pdf/X','https://arxiv.org.evil.invalid/x',
                                      'https://arxiv.org@localhost/', 'https://127.0.0.1/',
                                      'file:///local.pdf', 'https://arxiv.org:8000/'])
def test_only_public_sources(address):
    with pytest.raises(Unverified):
        fulltext.download(address)


def test_missing_fulltext_and_failure_are_distinct(monkeypatch):
    monkeypatch.setattr(scholarly, 'get_json', lambda *a, **k: dict(resultList=dict(result=[])))
    assert fulltext.locate(TARGET, CITING)['status'] == 'unavailable'
    monkeypatch.setattr(fulltext, 'download', lambda url: b'<html>no access</html>')
    result = fulltext.locate(TARGET, dict(CITING, pdf='https://arxiv.org/pdf/test'))
    assert result['status'] == 'failed' and not result['contexts']


def test_unsupported_model_claims_are_rejected(monkeypatch):
    calls = []
    def ask(prompt, system, *, config):
        calls.append(config['provider'])
        return json.dumps(dict(stance='support', quote='A totally invented replication', reason='R', purpose='P'))
    monkeypatch.setattr(stance.ai_provider, 'ask', ask)
    ctx = xml_contexts(XML, TARGET, CITING)[0]
    with pytest.raises(PermissionError):
        stance.assess(TARGET, CITING, ctx, 'openai', '', '', False)
    assert not calls
    with pytest.raises(ValueError):
        stance.assess(TARGET, CITING, ctx, 'ollama', '', '', False)
    assert calls == ['ollama']


def test_validate_quote_and_flag_groups():
    ctx, group = xml_contexts(XML, TARGET, CITING)
    for item, expected in [(ctx,'support'), (group,'uncertain')]:
        answer = json.dumps(dict(stance='support', quote=item['sentence'], reason='R', purpose='P'))
        assert stance.validated(answer, item)['stance'] == expected


def test_evidence_persistence_and_manual_precedence(tmp_path, monkeypatch):
    db = tmp_path / 'db.sqlite3'
    lib = Research(db)
    store = Evidence(db)
    monkeypatch.setattr(scholarly, 'search', lambda _: ([TARGET.copy()], []))
    monkeypatch.setattr(scholarly, 'citing', lambda *a: ([dict(CITING, pmcid='PMC123')],1,False))
    monkeypatch.setattr(fulltext, 'download', lambda url: XML)
    key = lib.search('test')['works'][0]['key']
    paper = work_key(lib.report(key)['works'][0])
    first = store.extract(key, paper)
    ctx = first['contexts'][0]
    store.annotate(key, paper, ctx['id'], 'manual', {'stance':'mention'})
    store.annotate(key, paper, ctx['id'], 'ai', {'stance':'uncertain'})
    monkeypatch.setattr(fulltext, 'download', lambda url: pytest.fail('cache missed'))
    again = Evidence(db).extract(key, paper)['contexts'][0]
    assert again['manual']['stance'] == 'mention' and again['ai']['stance'] == 'uncertain'
    store.annotate(key, paper, ctx['id'], 'manual', None)
    assert 'manual' not in store.records(key)[paper]['contexts'][0]
    with pytest.raises(KeyError):
        store.extract(key, 'wrong')
    with pytest.raises(KeyError):
        store.annotate(key, paper, 'invalid', 'manual', {'stance':'support'})


def test_publisher_url_recovery(monkeypatch):
    old = 'https://www.sciltp.com/obsolete'
    new = 'https://media.sciltp.com/current.pdf'
    def metadata(source, url, **params):
        assert source == scholarly.CR
        return {'message': {'link': [{'URL': new, 'content-type':'application/pdf'}]}}
    monkeypatch.setattr(scholarly, 'get_json', metadata)
    def download(link):
        if link == old:
            return b'<html>Moved</html>'
        assert link == new
        return pdf('Replication [4].', '[4] A longitudinal study of optimization.')
    monkeypatch.setattr(fulltext, 'download', download)
    result = fulltext.locate(TARGET, dict(CITING, free=True, pdf=old))
    assert result['status'] == 'matched' and result['url'] == new
    assert len(result['contexts']) == 1


def test_ollama_contract_no_network(monkeypatch):
    ctx = xml_contexts(XML, TARGET, CITING)[0]
    def fake_call(req, timeout):
        import io
        assert req.full_url == 'http://127.0.0.1:11434/api/chat'
        body = json.loads(req.data)
        assert body['model'] == 'test-local'
        assert json.loads(body['messages'][1]['content'])['sentence'] == ctx['sentence']
        response = json.dumps(dict(stance='support', quote=ctx['sentence'], reason='复现了结论', purpose='复现'))
        return io.BytesIO(json.dumps({'message':{'content':response}}).encode())
    monkeypatch.setattr(stance.ai_provider.urllib.request, 'urlopen', fake_call)
    got = stance.assess(TARGET, CITING, ctx, 'ollama', 'test-local', '', False)
    assert got['stance'] == 'support' and got['model'] == 'test-local'


def test_europe_pmc_paging(monkeypatch):
    cursors = []
    def get_json(provider,url,**params):
        assert 'CITES:42_MED' in params['query']
        cursors.append(params['cursorMark'])
        return {'resultList':{'result':[{'pmcid':'PMC21','title':'A study','pubYear':'2025'}]},
                'hitCount':58,'nextCursorMark':'next'}
    monkeypatch.setattr(scholarly,'get_json',get_json)
    a = dict(TARGET,pmid='42')
    page1, _, more1 = scholarly.citing(a, scholarly.EPMC, 1)
    _, _, more2 = scholarly.citing(a, scholarly.EPMC, 2)
    assert page1[0]['pmcid']=='PMC21' and more1 and not more2
    assert cursors==['*','next']


def test_no_stale_pdf_section_on_later_page():
    with pymupdf.open() as doc:
        doc.set_metadata({'title':CITING['title']})
        doc.new_page().insert_text((62, 60), 'Introduction\nPrior work [5].')
        doc.new_page().insert_text((62, 60), 'III. new heading\nDifferent section [5].')
        doc.new_page().insert_text((62, 60), 'References\n[5] A longitudinal study of optimization.')
        hits = pdf_contexts(doc.tobytes(), TARGET, CITING)
        assert [(c['section'],c['page']) for c in hits] == [('Introduction',1),('正文',2)]


def test_xml_window_continues_within_section():
    src = XML.replace(b'<p>Alpha. Beta. Gamma. Delta. Prior',b'<p>Alpha. Beta. Gamma. Delta.</p><p>Prior')
    hit = xml_contexts(src,TARGET,CITING)[0]
    assert hit['before'] == ['Beta.', 'Gamma.', 'Delta.']
    assert hit['after'] == ['Epsilon.', 'Zeta.', 'Eta.']


def test_pmc_backup_after_service_failure(monkeypatch):
    from urllib.error import HTTPError
    def get(url):
        if 'www.ebi.ac.uk' in url:
            raise HTTPError(url,500,'error',{},None)
        assert url.startswith('https://pmc.ncbi.nlm.nih.gov/') and url.endswith(':123')
        return (b'<OAI-PMH xmlns="urn:oai"><GetRecord><record><metadata>'+XML+
                b'</metadata></record></GetRecord></OAI-PMH>')
    monkeypatch.setattr(fulltext,'download',get)
    result = fulltext.locate(TARGET,dict(CITING,pmcid='PMC123'))
    assert result['status']=='matched' and len(result['contexts'])==2


def test_slow_stream_is_stopped(monkeypatch):
    import io
    class FakeOpener:
        def open(self, *args, **kwargs):
            return io.BytesIO(b'partial')
    clock = iter([0, 36])
    monkeypatch.setattr(fulltext, 'monotonic', lambda: next(clock))
    monkeypatch.setattr(fulltext, 'build_opener', lambda *args: FakeOpener())
    with pytest.raises(Unverified, match='过慢'):
        fulltext.download('https://arxiv.org/pdf/test')
