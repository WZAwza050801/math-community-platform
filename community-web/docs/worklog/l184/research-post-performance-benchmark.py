"""Benchmark real-corpus topic writes on a new, isolated SQLite backup.

The source is read-only. Never point COMMUNITY_DB at a shared research database.
Run from community-web with SOURCE_INDEX and BENCH_DIR explicitly set.
"""
import cProfile
import json
import os
from pathlib import Path
import pstats
import re
import sqlite3
import time

source = Path(os.environ['SOURCE_INDEX']).resolve(strict=True)
destination = Path(os.environ['BENCH_DIR']).resolve()
destination.mkdir(parents=True, exist_ok=False)
site = destination / 'site.sqlite'
with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(site) as dst:
    src.backup(dst)

os.environ.update(SITE_ENV='test', DEMO_FIXTURES='0', COMMUNITY_DB=str(site),
                  PROBLEM_RESEARCH_ACCESS='loopback', SESSION_SECRET='isolated-performance-benchmark')
for key in ('PROBLEM_EDITORIAL_DB', 'PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB'):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient
from site_app.db import init_db
from site_app.research_bootstrap_l188 import bootstrap

init_db(site)
bootstrap(site)
with sqlite3.connect(site) as db:
    problem_count = db.execute('SELECT count(*) FROM problems').fetchone()[0]
    card_count = db.execute('SELECT count(*) FROM research_cards').fetchone()[0]
    uid = db.execute('SELECT problem_uid FROM problems ORDER BY problem_uid LIMIT 1').fetchone()[0]
    db.execute("INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified) "
               "VALUES('benchmark-user','benchmark-user','benchmark@example.invalid','x','Benchmark',1,1)")
    db.execute("INSERT INTO sessions VALUES('benchmark-session','benchmark-user',1,'benchmark-csrf','2999-01-01T00:00:00Z')")
assert problem_count == 12786 and card_count == 16250, (problem_count, card_count)

from site_app.internal_archive import app
import site_app.writes as writes
results = []
profile = cProfile.Profile()
index_seconds = []
original_reindex = writes.reindex
original_reindex_topic = writes.reindex_topic


def measured_reindex(conn):
    start = time.perf_counter()
    profile.enable()
    try:
        return original_reindex(conn)
    finally:
        profile.disable()
        index_seconds.append(round(time.perf_counter() - start, 4))


writes.reindex = measured_reindex


def measured_reindex_topic(conn, topic_id):
    start = time.perf_counter()
    profile.enable()
    try:
        return original_reindex_topic(conn, topic_id)
    finally:
        profile.disable()
        index_seconds.append(round(time.perf_counter() - start, 4))


writes.reindex_topic = measured_reindex_topic
with TestClient(app) as client:
    client.cookies.set('session', 'benchmark-session')
    for number in range(3):
        compose = client.get(f'/internal/problems/{uid}/discuss')
        assert compose.status_code == 200
        intent = re.search(r'name="intentId" value="([^"]+)"', compose.text).group(1)
        data = {'writeCsrf': 'benchmark-csrf', 'intentId': intent, 'problemUid': uid,
                'topicKind': 'discussion', 'title': f'隔离基准研究讨论 {number}',
                'sourceMarkdown': f'基准公开内容 {number} [replyview]BENCHMARK-SECRET[/replyview]'}
        start = time.perf_counter()
        response = client.post('/communities/research-problems/compose', data=data, follow_redirects=False)
        elapsed = time.perf_counter() - start
        assert response.status_code == 303, (response.status_code, response.text[:500])
        results.append(round(elapsed, 4))
    with sqlite3.connect(site) as db:
        public = db.execute("SELECT count(*) FROM search_doc WHERE kind='discussion' AND title LIKE '隔离基准研究讨论%'").fetchone()[0]
        secret = db.execute("SELECT count(*) FROM search_doc WHERE kind='discussion' AND body LIKE '%benchmark-secret%'").fetchone()[0]
    assert public == 3 and secret == 0, (public, secret)
profile.dump_stats(str(destination / 'request.prof'))
with (destination / 'profile.txt').open('w', encoding='utf-8') as output:
    pstats.Stats(profile, stream=output).sort_stats('cumulative').print_stats(30)
print(json.dumps({'problem_count': problem_count, 'card_count': card_count,
                  'post_seconds': results, 'reindex_seconds': index_seconds,
                  'indexed_topics': public, 'indexed_secret': secret,
                  'data_copy': str(site), 'profile': str(destination / 'profile.txt')}, ensure_ascii=False))
