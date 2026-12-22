"""Selected citing records, evidence provenance and conservative local hints."""
import json

import pymupdf
import pytest

from app import fulltext, scholarly as api, stance
from app.evidence import Evidence
from app.incoming import Unverified, pdf_contexts
from app.library import Collection, bibliography
from app.research import Research, work_key


TARGET = dict(title='Citation records across databases', doi='10.5555/target', oa_id='W1234',
              sources=[api.CR], authors=['A'])
CITING = dict(title='A replication experiment on citation records', doi='10.5555/citing',
              authors=['B'], sources=[api.OA], year=2022, oa_id='W4567')


def paper(text='We replicated the results of [3].', title=CITING['title'], doi=CITING['doi'],
          ref='[3] A. Citation records across databases. 10.5555/target'):
    with pymupdf.open() as doc:
        doc.set_metadata({'title':title})
        doc.new_page().insert_text((50,60), title + '\n' + doi + '\nResults\n' + text)
        doc.new_page().insert_text((50,60), 'References\n' + ref)
        return doc.tobytes()


@pytest.fixture
def linked(tmp_path, monkeypatch):
    db=tmp_path/'library.sqlite3'
    lib=Research(db)
    monkeypatch.setattr(api,'search',lambda _: ([dict(TARGET)],[]))
    key=lib.search('citation records')['works'][0]['key']
    monkeypatch.setattr(api,'citing',lambda *a: ([dict(CITING,doi='')],1,False))
    citing=lib.report(key)['works'][0]
    return db, lib, Evidence(db), key, work_key(citing)


def test_doi_enrichment_preserves_existing_review(linked, monkeypatch):
    db,lib,ev,key,edge=linked
    # The old database only knows the provider identifier, not a DOI.
    ev.save(key,edge,dict(status='matched',contexts=[dict(id='ctx',manual=dict(stance='mention'))]))
    monkeypatch.setattr(api,'citing',lambda *a: ([dict(CITING)],1,False))
    report=lib.report(key,'refresh')
    assert len(report['works']) == 1 and report['works'][0]['doi']==CITING['doi']
    assert work_key(report['works'][0]) == edge
    assert ev.pair(key,edge)[1]['doi']==CITING['doi']
    assert ev.records(key)[work_key(Research(db).report(key)['works'][0])]['contexts'][0]['manual']['stance']=='mention'


def test_wrong_pdf_does_not_rewrite_record(linked):
    db,lib,ev,key,edge=linked
    previous=dict(status='failed',contexts=[],reason='offline')
    ev.save(key,edge,previous)
    with pytest.raises(Unverified):
        ev.local_pdf(key,edge,paper(title='A different article',doi='10.5555/other'))
    with pytest.raises(Unverified):
        ev.local_pdf(key,edge,paper(ref='[3] Unrelated work. 10.5555/other'))
    assert ev.read(key,edge)==previous
    with pytest.raises(KeyError):
        ev.local_pdf(key,'0'*32,paper())


def test_local_pdf_is_bound_to_citing_article_and_review(linked, monkeypatch):
    db,lib,ev,key,edge=linked
    monkeypatch.setattr(fulltext,'locate',lambda *a: pytest.fail('local PDF went online'))
    doc=Collection(db).import_pdf(paper(),'local.pdf')['doc']
    saved=ev.local_pdf(key,edge,Collection(db).pdf(doc['id']),doc['id'])
    assert saved['status']=='matched' and saved['local'] and saved['doc_id']==doc['id']
    assert 'url' not in saved and saved['contexts'][0]['page']==1
    cid=saved['contexts'][0]['id']
    annotated=ev.annotate(key,edge,cid,'manual',dict(stance='uncertain'))
    assert ev.local_pdf(key,edge,paper())==annotated
    assert ev.extract(key,edge,True)==annotated
    assert 'local.pdf' not in json.dumps(annotated)


def test_pdf_with_wrong_doi_and_same_title_rejected():
    with pytest.raises(Unverified):
        pdf_contexts(paper(doi='10.5555/other'),TARGET,CITING,local=True)


@pytest.mark.parametrize('text,kind',[
    ('Our findings are consistent with those of [3].','support'),
    ('We independently replicated the results of [3].','support'),
    ('本研究结果与文献[3]一致。','support'),
    ('We could not reproduce the results of [3].','contrast'),
    ('Our results contradict those reported in [3].','contrast'),
    ('本文未能复现文献[3]中的结果。','contrast'),
    ('We used the algorithm from [3].','mention'),
    ('本文采用了文献[3]的方法。','mention'),
    ('The paper [3] is highly cited.','uncertain'),
    ('We would like to confirm the findings of [3].','uncertain'),
    ('A model [3] may support various languages.','uncertain'),
    ('We found no evidence that the results confirm [3].','uncertain'),
    ('We replicated the results of [3] but failed to reproduce its main result.','uncertain'),
])
def test_hints_are_conservative_and_verbatim(text,kind):
    item=dict(sentence=text,marker='[3]',grouped=False)
    hint=stance.screen(item)
    assert hint['stance']==kind
    if kind!='uncertain':
        assert hint['cue'] and hint['cue'] in text
    assert 'manual' not in item and 'ai' not in item


def test_grouped_and_missing_evidence_never_force_a_verdict():
    assert stance.screen(dict(sentence='We replicated [3,4].',marker='[3,4]',grouped=True))['stance']=='uncertain'
    assert stance.screen(dict(sentence='We replicated the earlier result.',marker='[3]',grouped=False))['stance']=='uncertain'


def test_numbered_references_keep_original_citation():
    rows=pdf_contexts(paper(text='We used a method [ 3 ].'),TARGET,CITING)
    assert rows and rows[0]['marker']=='[ 3 ]'
    assert not rows[0]['grouped']


def test_outgoing_references_follow_id_order_and_progress_when_missing(linked,monkeypatch):
    db,_,_,key,_=linked
    def fetch(source,url,**params):
        if 'filter' not in params:
            return {'referenced_works':[f'https://openalex.org/W{i}' for i in range(1,54)]}
        ids=params['filter'].split(':')[1].split('|')
        return dict(results=[dict(id=x,title='Article '+x) for x in reversed(ids) if x!='W7'])
    monkeypatch.setattr(api,'get_json',fetch)
    first=bibliography(Collection(db),key)
    assert first['total']==53 and len(first['works'])==49 and first['next']==50
    assert first['works'][0]['oa_id']=='W1'
    second=bibliography(Collection(db),key,first['next'])
    assert second['next'] is None and [w['oa_id'] for w in second['works']]==['W51','W52','W53']



def test_legacy_orphan_is_recovered_without_recomputing_quote_ids(linked):
    import sqlite3
    from contextlib import closing
    db,lib,ev,key,edge=linked
    ev.save(key,edge,dict(status='matched',contexts=[dict(id='original-id',manual=dict(stance='support'))]))
    with closing(sqlite3.connect(db)) as conn,conn:
        old=json.loads(conn.execute('SELECT result FROM reports WHERE id=?',(key,)).fetchone()[0])
        old['works']=[dict(CITING)]
        conn.execute('UPDATE reports SET result=? WHERE id=?',(json.dumps(old),key))
    assert work_key(lib.report(key)['works'][0])==edge
    assert ev.pair(key,edge)[1]['doi']==CITING['doi']
    assert ev.read(key,edge)['contexts'][0]['id']=='original-id'


def test_scan_uses_only_ocr_of_empty_pages(linked):
    with pymupdf.open() as doc:
        doc.new_page()
        doc.new_page()
        raw=doc.tobytes()
    _,_,ev,key,edge=linked
    recognized={'1':CITING['title']+'\nWe used their method [3].',
                '2':'References\n[3] Test paper. 10.5555/target'}
    record=ev.local_pdf(key,edge,raw,'a'*32,recognized)
    assert 'OCR' in record['contexts'][0]['method']
    assert record['contexts'][0]['page']==1
    rows=pdf_contexts(paper(),TARGET,CITING,local=True,recognized=recognized)
    assert 'replicated' in rows[0]['sentence']


def test_screen_does_not_change_saved_decisions():
    item=dict(sentence='In [75], an algorithm has been proposed.',marker='[75]',grouped=False,
              manual=dict(stance='uncertain'))
    record=dict(contexts=[item])
    hinted=stance.with_hints(record)
    assert hinted['contexts'][0]['hint']['stance']=='mention'
    assert hinted['contexts'][0]['manual']==item['manual'] and 'hint' not in item
    assert stance.screen(dict(sentence='Our results were not consistent with [3].',marker='[3]'))['stance']=='contrast'
