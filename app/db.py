import sqlite3
from contextlib import contextmanager
from .paths import DB_PATH


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA foreign_keys=ON')
            yield conn
    finally:
        conn.close()


def initialize():
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS papers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            authors TEXT DEFAULT '', year TEXT DEFAULT '', doi TEXT DEFAULT '',
            path TEXT NOT NULL UNIQUE, abstract TEXT DEFAULT '', full_text TEXT DEFAULT '',
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, paper_id INTEGER,
            content TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS paper_pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, paper_id INTEGER NOT NULL,
            page_number INTEGER NOT NULL, page_text TEXT DEFAULT '',
            UNIQUE(paper_id, page_number),
            FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS references_found (
            id INTEGER PRIMARY KEY AUTOINCREMENT, paper_id INTEGER NOT NULL,
            raw_text TEXT NOT NULL, doi TEXT DEFAULT '', verified INTEGER DEFAULT 0,
            FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS citation_contexts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, paper_id INTEGER NOT NULL,
            reference_number INTEGER NOT NULL, reference_text TEXT NOT NULL,
            page_number INTEGER NOT NULL, marker TEXT NOT NULL, context TEXT NOT NULL,
            stance TEXT NOT NULL, confidence REAL NOT NULL, reason TEXT NOT NULL,
            FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS doi_verifications (
            doi TEXT PRIMARY KEY, status TEXT NOT NULL, metadata_json TEXT NOT NULL,
            checked_at TEXT DEFAULT CURRENT_TIMESTAMP
        )''')


def add_paper(meta, pages=None, references=None):
    with connect() as db:
        db.execute('''INSERT OR IGNORE INTO papers(title,authors,year,doi,path,abstract,full_text)
                      VALUES(?,?,?,?,?,?,?)''', tuple(meta.get(k, '') for k in
                      ('title','authors','year','doi','path','abstract','full_text')))
        row = db.execute('SELECT id FROM papers WHERE path=?', (meta['path'],)).fetchone()
        if not row:
            return None, False
        paper_id = row['id']
        inserted = db.execute('SELECT changes()').fetchone()[0] > 0
        if pages:
            db.executemany('INSERT OR IGNORE INTO paper_pages(paper_id,page_number,page_text) VALUES(?,?,?)',
                           [(paper_id, i, text) for i, text in enumerate(pages, 1)])
        if references:
            db.execute('DELETE FROM references_found WHERE paper_id=?', (paper_id,))
            db.executemany('INSERT INTO references_found(paper_id,raw_text,doi) VALUES(?,?,?)',
                           [(paper_id, r.raw_text, r.doi) for r in references])
        return paper_id, inserted


def list_papers(query=''):
    with connect() as db:
        q = f'%{query}%'
        return db.execute('''SELECT id,title,authors,year,doi,path FROM papers
            WHERE title LIKE ? OR authors LIKE ? OR doi LIKE ? ORDER BY added_at DESC''', (q,q,q)).fetchall()


def get_paper(pid):
    with connect() as db:
        return db.execute('SELECT * FROM papers WHERE id=?', (pid,)).fetchone()


def get_pages(paper_id):
    with connect() as db:
        return db.execute('SELECT page_number,page_text FROM paper_pages WHERE paper_id=? ORDER BY page_number',
                          (paper_id,)).fetchall()


def get_references(paper_id):
    with connect() as db:
        return db.execute('SELECT raw_text,doi,verified FROM references_found WHERE paper_id=? ORDER BY id',
                          (paper_id,)).fetchall()



def replace_citation_contexts(paper_id, items):
    with connect() as db:
        db.execute('DELETE FROM citation_contexts WHERE paper_id=?', (paper_id,))
        sql = ('INSERT INTO citation_contexts(paper_id,reference_number,reference_text,'
               'page_number,marker,context,stance,confidence,reason) VALUES(?,?,?,?,?,?,?,?,?)')
        db.executemany(sql, [(paper_id, x['reference_number'], x['reference_text'],
            x['page_number'], x['marker'], x['context'], x['stance'], x['confidence'], x['reason'])
            for x in items])


def get_citation_contexts(paper_id):
    with connect() as db:
        return db.execute('SELECT * FROM citation_contexts WHERE paper_id=? ORDER BY page_number,id',
                          (paper_id,)).fetchall()



def get_doi_verification(doi):
    with connect() as db:
        return db.execute('SELECT * FROM doi_verifications WHERE doi=?', (doi,)).fetchone()


def cache_doi_verification(doi, metadata):
    import json
    with connect() as db:
        db.execute('''INSERT INTO doi_verifications(doi,status,metadata_json,checked_at)
            VALUES(?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(doi) DO UPDATE SET
            status=excluded.status, metadata_json=excluded.metadata_json, checked_at=CURRENT_TIMESTAMP''',
            (doi, metadata.get('status', 'unknown'), json.dumps(metadata, ensure_ascii=False)))
