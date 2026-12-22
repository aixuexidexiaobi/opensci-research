"""Persistent local search cache and incoming citation snapshots."""
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from threading import Lock

from . import scholarly as api


def stamp():
    return int(time.time())


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def work_key(w):
    if w.get('edge_key'):
        return w['edge_key']
    kind = next(k for k in ('doi', 'oa_id', 'ss_id', 'pmcid') if w.get(k))
    return hashlib.sha256(f'{kind}:{w[kind]}'.encode()).hexdigest()[:32]


def self_citation(target, work):
    if set(target.get('author_ids', [])) & set(work.get('author_ids', [])):
        return 'id'
    names = {a.casefold().strip() for a in target['authors']}
    if names.intersection(a.casefold().strip() for a in work['authors']):
        return 'name'
    return ''


class Research:
    def __init__(self, path):
        self.path = path
        self.sync = Lock()
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS searches(query TEXT PRIMARY KEY, result TEXT);
                CREATE TABLE IF NOT EXISTS targets(id TEXT PRIMARY KEY, paper TEXT);
                CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, updated INTEGER, result TEXT);
            """)

    def search(self, query, refresh=False):
        key = api.parse_doi(query) or query.strip().casefold()
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT result FROM searches WHERE query=?', (key,)).fetchone()
            cached = json.loads(row[0]) if row else None
            if cached and not refresh and stamp() - cached['updated'] < 86400:
                return dict(cached, cached=True)
            works, warnings = api.search(query)
            if not works and cached:
                return dict(cached, cached=True, warnings=warnings + ['未取得新结果，已保留本地记录。'])
            for w in works:
                w['key'] = work_key(w)
            result = dict(works=works, warnings=warnings, updated=stamp(), cached=False)
            if works:
                with db:
                    db.executemany('INSERT OR REPLACE INTO targets VALUES(?,?)',
                                   [(w['key'], encode(w)) for w in works])
                    db.execute('INSERT OR REPLACE INTO searches VALUES(?,?)', (key, encode(result)))
            return result

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT id, updated, json_extract(result, '$.target.title'),
                                 json_array_length(result, '$.works') FROM reports
                                 ORDER BY updated DESC, rowid DESC""")
            return [dict(key=k, updated=t, title=title, size=n) for k, t, title, n in rows]

    def report(self, key, action='open', source=api.OA, email=''):
        with self.sync, closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT result FROM reports WHERE id=?', (key,)).fetchone()
            if row:
                report = json.loads(row[0])
                # Keep reviews addressable when a second index later supplies a DOI.
                old = [w for w in report['works'] if not w.get('edge_key')]
                if old:
                    keys = set()
                    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence'").fetchone():
                        keys = {r[0] for r in db.execute('SELECT citing FROM evidence WHERE target=?', (key,))}
                    for work in old:
                        primary = work_key(work)
                        alternatives = {work_key({field:work[field]}) for field in ('oa_id','ss_id','pmcid')
                                        if work.get(field)} & keys
                        work['edge_key'] = (alternatives.pop() if primary not in keys and len(alternatives)==1
                                            else primary)
                    with db:
                        db.execute('UPDATE reports SET result=? WHERE id=?', (encode(report), key))
                if action == 'open' and report['pages'] and not email:
                    return dict(report, cached=True, added=0, warnings=[])
            else:
                row = db.execute('SELECT paper FROM targets WHERE id=?', (key,)).fetchone()
                if not row:
                    raise KeyError(key)
                report = dict(target=json.loads(row[0]), works=[], pages={}, updated=None)
            target = report['target']
            if action == 'refresh':
                current = db.execute('SELECT paper FROM targets WHERE id=?', (key,)).fetchone()
                if current:
                    target = report['target'] = api.combine(json.loads(current[0]), target)
            warnings = api.check_doi(target, email)
            pages = report['pages']
            before = len(report['works'])
            changed = False
            sources = [source]
            if action == 'open':
                if pages:
                    sources = []
                elif target.get('oa_id'):
                    sources = [api.OA, api.SS] if target['doi'] else [api.OA]
                else:
                    sources = [api.SS, api.OA] if target['doi'] else [api.SS]
            for provider in sources:
                prev = pages.get(provider)
                next_page = action == 'next' and prev
                if next_page and not prev['more']:
                    break
                number = prev['page'] + 1 if next_page else 1
                try:
                    works, total, more = api.citing(target, provider, number)
                except api.LookupFailure as e:
                    warnings.append(str(e))
                    continue
                # A first-page refresh starts pagination over but retains previously seen edges.
                report['works'] = api.unique(works + report['works'])
                pages[provider] = dict(page=number, total=total, more=more, updated=stamp())
                changed = True
                report['updated'] = stamp()
                break
            for w in report['works']:
                w.setdefault('edge_key', work_key(w))
                w['shared'] = self_citation(target, w)
            if pages:
                with db:
                    db.execute('INSERT OR REPLACE INTO reports VALUES(?,?,?)',
                               (key, report['updated'], encode(report)))
            return dict(report, cached=bool(pages and not changed),
                        added=len(report['works']) - before, warnings=warnings)
