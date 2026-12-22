"""Evidence is tied to an incoming edge. Never accept client-supplied titles, URLs or excerpts."""
import hashlib
import json
import sqlite3
from contextlib import closing
from threading import Lock

from . import fulltext
from .incoming import Unverified, pdf_contexts
from .research import encode, stamp, work_key


class Evidence:
    def __init__(self, path):
        self.path = path
        self.lock = Lock()
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS evidence(
                target TEXT, citing TEXT, result TEXT NOT NULL, PRIMARY KEY(target, citing))""")
            db.commit()

    def records(self, target):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute('SELECT citing, result FROM evidence WHERE target=?', (target,))
            return {key: json.loads(row) for key, row in rows}

    def pair(self, target, citing):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT result FROM reports WHERE id=?', (target,)).fetchone()
        if row:
            report = json.loads(row[0])
            for work in report['works']:
                if work_key(work) == citing:
                    return report['target'], work
        raise KeyError('文献不在此引文报告中。')

    def read(self, target, citing):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT result FROM evidence WHERE target=? AND citing=?', (target, citing)).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, target, citing, result):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT OR REPLACE INTO evidence VALUES(?,?,?)', (target, citing, encode(result)))
        return result

    def extract(self, target, citing, retry=False):
        a, b = self.pair(target, citing)
        previous = self.read(target, citing)
        if previous and (not retry or previous['contexts']):
            return previous
        return self.store_result(target, citing, fulltext.locate(a, b))

    def local_pdf(self, target, citing, raw, doc_id='', recognized=None):
        a, b = self.pair(target, citing)
        previous = self.read(target, citing)
        if previous and previous['contexts']:
            return previous
        hits = pdf_contexts(raw, a, b, local=True, recognized=recognized)
        if not hits:
            raise Unverified('已匹配施引论文，但未在正文中定位到目标引文。请检查参考文献和编号。')
        return self.store_result(target, citing, dict(status='matched', format='PDF', local=True,
                                                      doc_id=doc_id, contexts=hits))

    def store_result(self, target, citing, result):
        result['checked'] = stamp()
        for i, ctx in enumerate(result['contexts']):
            ctx['id'] = hashlib.sha256(encode([target, citing, i, ctx]).encode()).hexdigest()[:24]
        with self.lock:
            current = self.read(target, citing)
            if current and (current['contexts'] or (current['status'] == 'unmatched' and result['status'] == 'failed')):
                return current
            return self.save(target, citing, result)

    @staticmethod
    def find(record, cid):
        if record:
            for item in record['contexts']:
                if item['id'] == cid:
                    return item
        raise KeyError('该引文已不可用，请重新打开报告。')

    def annotate(self, target, citing, cid, field, value):
        with self.lock:
            record = self.read(target, citing)
            ctx = self.find(record, cid)
            if value:
                ctx[field] = value
            else:
                ctx.pop(field, None)
            return self.save(target, citing, record)
