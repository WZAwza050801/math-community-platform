"""Compare the benchmark copy's entire incremental index with a full rebuild."""
import hashlib
import json
import os
from pathlib import Path

from site_app.db import connect, reindex

site = Path(os.environ['BENCH_DIR']).resolve(strict=True) / 'site.sqlite'
if not site.is_file() or not site.parent.name.startswith('community-l184-cf-'):
    raise ValueError('Only the explicitly named benchmark copy may be rebuilt')


def snapshot(db, query):
    digest = hashlib.sha256()
    count = 0
    for row in db.execute(query):
        digest.update(json.dumps(tuple(row), ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
        digest.update(b'\n')
        count += 1
    return {'rows': count, 'sha256': digest.hexdigest()}


with connect(site) as db:
    queries = {'documents': 'SELECT * FROM search_doc ORDER BY doc_key',
               'fts': 'SELECT doc_key,title,body FROM search_fts ORDER BY doc_key,title,body'}
    before = {name: snapshot(db, query) for name, query in queries.items()}
    reindex(db)
    after = {name: snapshot(db, query) for name, query in queries.items()}
    db.rollback()
print(json.dumps({'before': before, 'after': after, 'matches': before == after}, ensure_ascii=False))
if before != after:
    raise SystemExit('Incremental and full indexes differ')
