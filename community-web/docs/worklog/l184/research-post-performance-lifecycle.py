"""Exercise correction/withdrawal/restore on a fresh full-corpus benchmark copy."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3

source = Path(os.environ['SOURCE_BENCH']).resolve(strict=True)
destination = Path(os.environ['LIFECYCLE_BENCH']).resolve()
destination.mkdir(exist_ok=False)
site = destination / 'site.sqlite'
with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(site) as dst:
    src.backup(dst)
with sqlite3.connect(site) as db:
    topic = db.execute("SELECT id FROM topics WHERE title='隔离基准研究讨论 0'").fetchone()[0]
    assert db.execute('SELECT count(*) FROM problems').fetchone()[0] == 12786
    db.execute("INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified,roles) "
               "VALUES('benchmark-staff','benchmark-staff','staff@example.invalid','x','Staff',1,1,'[\"staff\"]')")
    db.execute("INSERT INTO sessions VALUES('benchmark-staff-session','benchmark-staff',1,'benchmark-staff-csrf','2999-01-01T00:00:00Z')")

os.environ.update(SITE_ENV='test', DEMO_FIXTURES='0', COMMUNITY_DB=str(site),
                  PROBLEM_RESEARCH_ACCESS='loopback', SESSION_SECRET='isolated-performance-lifecycle')
for key in ('PROBLEM_EDITORIAL_DB', 'PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB'):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient
from site_app.db import connect, reindex
from site_app.internal_archive import app
from site_app import writes


def forbid_rebuild(conn):
    raise AssertionError('A topic lifecycle operation rebuilt the entire index')


writes.reindex = forbid_rebuild
marker = '全库生命周期更正字词'
with TestClient(app) as client:
    client.cookies.set('session', 'benchmark-session')
    author = {'X-CSRF-Token': 'benchmark-csrf'}
    changed = client.post(f'/api/v1/discussions/{topic}/posts/1/corrections', headers=author,
                          json={'sourceMarkdown': marker + ' [replyview]生命周期秘密[/replyview]',
                                'reason': '隔离性能验证', 'expectedVersion': 1,
                                'intentId': 'benchmark-correct-lifecycle'})
    assert changed.status_code == 200 and changed.json()['state'] == 'published', changed.text

    def found():
        response = client.get('/api/v1/search', params={'q': marker, 'scope': 'discussion'})
        assert response.status_code == 200
        return any(item['id'] == str(topic) for item in response.json()['items'])

    assert found()
    client.cookies.set('session', 'benchmark-staff-session')
    staff = {'X-CSRF-Token': 'benchmark-staff-csrf'}
    endpoint = f'/api/v1/staff/discussions/{topic}/actions'
    withdrawn = client.post(endpoint, headers=staff, json={'action': 'withdraw_topic', 'reason': '隔离验证',
        'expectedVersion': 1, 'intentId': 'benchmark-withdraw-lifecycle'})
    assert withdrawn.status_code == 200 and not found(), withdrawn.text
    restored = client.post(endpoint, headers=staff, json={'action': 'restore_topic', 'reason': '隔离验证',
        'expectedVersion': withdrawn.json()['version'], 'intentId': 'benchmark-restore-lifecycle'})
    assert restored.status_code == 200 and found(), restored.text


def digest(db, query):
    value = hashlib.sha256()
    count = 0
    for row in db.execute(query):
        value.update(json.dumps(tuple(row), ensure_ascii=False, separators=(',', ':')).encode('utf-8') + b'\n')
        count += 1
    return count, value.hexdigest()


with connect(site) as db:
    queries = ('SELECT * FROM search_doc ORDER BY doc_key',
               'SELECT doc_key,title,body FROM search_fts ORDER BY doc_key,title,body')
    before = [digest(db, query) for query in queries]
    assert db.execute("SELECT count(*) FROM search_doc WHERE body LIKE '%生命周期秘密%'").fetchone()[0] == 0
    reindex(db)
    after = [digest(db, query) for query in queries]
    db.rollback()
assert before == after
print(json.dumps({'problems': 12786, 'topic': topic, 'corrected': True, 'withdrawn': True,
                  'restored': True, 'secret_indexed': False, 'index_matches_full_rebuild': True,
                  'index_digests': before}, ensure_ascii=False))
