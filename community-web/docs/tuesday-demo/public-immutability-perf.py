"""Synthetic local PostgreSQL baseline; no real cards, approvals or browser requests."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

PROJECT = Path(__file__).resolve().parents[3]
API = PROJECT / 'ai_math_recommend' / 'apps' / 'api'
OUTPUT = Path(__file__).with_name('public-immutability-perf-v1.json')
url = os.environ['AI_MATH_IMMUTABILITY_PERF_DB']
parsed = make_url(url)
assert (parsed.drivername, parsed.host, parsed.port, parsed.username, parsed.password, parsed.database, dict(parsed.query)) == (
    'postgresql+psycopg', '127.0.0.1', 25436, 'l184', None, 'aimath_immutable_perf_v1', {})
assert not OUTPUT.exists()
engine = create_engine(url)
with engine.connect() as conn:
    assert conn.execute(text('show cluster_name')).scalar_one() == 'l184-immutable-v1'
    assert Path(conn.execute(text('show data_directory')).scalar_one()).resolve() == Path(
        r'D:\l184-postgresql-isolated-v1\cluster-v36').resolve()
    assert inspect(conn).get_table_names() == []
result = subprocess.run([sys.executable, '-m', 'alembic', '-c', str(API / 'alembic.ini'), 'upgrade', 'head'],
                        cwd=API, env={**os.environ, 'DATABASE_URL': url}, text=True, capture_output=True)
assert result.returncode == 0, result.stderr
sys.path.insert(0, str(API))
from app.public_projection import build_public_projection
from app.publication_service import draw_active_public, search_active_public

clock = datetime.now(timezone.utc)
insert_card = text('INSERT INTO cards (problem_id,title,primary_domain,open_status,lifecycle_state,publishable,version,card_json,created_at,updated_at) '
                   'VALUES (:id,:title,:domain,:status,:lifecycle,:published,:version,:body,:created,:updated)')
insert_revision = text('INSERT INTO public_card_revisions '
                       '(problem_id,approval_version,reviewed_version,published_version,projection_json,projection_hash,publisher,published_at) '
                       'VALUES (:id,2,1,3,:body,:hash,:publisher,:created)')
insert_pointer = text('INSERT INTO public_card_pointers (problem_id,approval_version) VALUES (:id,2)')


def add_range(start, stop):
    cards, revisions, pointers = [], [], []
    for index in range(start, stop):
        problem_id = f'SYN-{index:06}'
        card = {'problem_id': problem_id, 'identity': {'title': f'合成数学题 {index}', 'aliases': [f'synthetic-{index}']},
                'statements': {'original': {'text': '仅供测试的合成陈述。' * 10},
                               'normalized': {'text': '仅供测试的合成规范陈述。'},
                               'reader_summary': {'one_sentence': '合成演示数据，不是真实发布。'}},
                'classification': {'primary_domain': 'synthetic', 'topics': ['合成']},
                'open_status': {'status': 'status_uncertain'}, 'publication': {'visibility': 'public'}}
        projection = build_public_projection(card, reviewed_version=1)
        encoded = json.dumps(projection, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        cards.append({'id': problem_id, 'title': card['identity']['title'], 'domain': 'synthetic',
                      'status': 'status_uncertain', 'lifecycle': 'published', 'published': True,
                      'version': 3, 'body': '{}', 'created': clock, 'updated': clock})
        revisions.append({'id': problem_id, 'body': encoded, 'hash': hashlib.sha256(encoded.encode('utf-8')).hexdigest(),
                          'publisher': 'synthetic-only', 'created': clock.isoformat()})
        pointers.append({'id': problem_id})
    with engine.begin() as conn:
        for statement, rows in ((insert_card, cards), (insert_revision, revisions), (insert_pointer, pointers)):
            conn.execute(statement, rows)


def sample(fn):
    samples = []
    for _ in range(4):
        with Session(engine) as db:
            start = time.perf_counter()
            result = fn(db)
            duration = (time.perf_counter() - start) * 1000
        samples.append(duration)
    return result, {'first_ms': round(samples[0], 2), 'warm_ms': [round(value, 2) for value in samples[1:]],
                    'warm_median_ms': round(statistics.median(samples[1:]), 2)}


measurements = []
start = 0
for size in (100, 1000, 10000):
    add_range(start, size)
    search, search_time = sample(lambda db: search_active_public(db, query='不存在的合成标识', domain='', page=1, page_size=20))
    draw, draw_time = sample(lambda db: draw_active_public(db, domain='synthetic', n=10))
    assert search['total'] == 0 and len(draw['draws']) == min(10, size)
    measurements.append({'published_snapshots': size, 'search_no_match': search_time, 'draw_ten': draw_time})
    start = size
record = {'environment': 'Windows; local PostgreSQL 17.12; same process; warm OS/database cache; sequential single client',
          'dataset': 'directly inserted synthetic projections, not real approvals or real cards',
          'sampling': 'one first request and three warmed requests per operation; service functions only, no HTTP',
          'measurements': measurements}
OUTPUT.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(record, ensure_ascii=False))
engine.dispose()
