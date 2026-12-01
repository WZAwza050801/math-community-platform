"""Measure only the experimental guard on a known synthetic loopback database."""
import json
import os
from pathlib import Path
import statistics
import sys
import time

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url

PROJECT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT / 'ai_math_recommend' / 'apps' / 'api'))
from app.publication_guard import postgres_guards_valid

url = os.environ['AI_MATH_GUARD_BENCH_DB']
phase = os.environ['AI_MATH_GUARD_BENCH_PHASE']
assert phase in {'before', 'after', 'locked', 'locked_nowait', 'row_exclusive', 'final'}
parsed = make_url(url)
assert (parsed.drivername, parsed.host, parsed.port, parsed.username, parsed.password, parsed.database, dict(parsed.query)) == (
    'postgresql+psycopg', '127.0.0.1', 25436, 'l184', None, 'aimath_l184_routes_ec_v2', {})
output = Path(__file__).with_name(f'public-guard-benchmark-{phase}.json')
assert not output.exists()
engine = create_engine(url)
with engine.connect() as conn:
    assert conn.execute(text('show cluster_name')).scalar_one() == 'l184-immutable-v1'
    assert Path(conn.execute(text('show data_directory')).scalar_one()).resolve() == Path(
        r'D:\l184-postgresql-isolated-v1\cluster-v36').resolve()
    for _ in range(5):
        assert postgres_guards_valid(conn)
    conn.rollback()
    statements = []
    def count(*_):
        statements.append(1)
    event.listen(engine, 'before_cursor_execute', count)
    values = []
    for _ in range(30):
        start = time.perf_counter()
        assert postgres_guards_valid(conn)
        values.append((time.perf_counter() - start) * 1000)
        conn.rollback()
    event.remove(engine, 'before_cursor_execute', count)
ordered = sorted(values)
result = {'phase': phase, 'environment': 'Windows, PostgreSQL 17.12, loopback, one warm connection',
          'sample_count': len(values), 'sql_statements_per_check': len(statements) / len(values),
          'median_ms': round(statistics.median(values), 3), 'p95_ms': round(ordered[28], 3),
          'min_ms': round(ordered[0], 3), 'max_ms': round(ordered[-1], 3)}
output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False))
engine.dispose()
