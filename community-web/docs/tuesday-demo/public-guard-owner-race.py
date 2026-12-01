"""Test only a rollback-only owner action on the dedicated synthetic instance."""
import json
import os
from pathlib import Path
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

PROJECT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT / 'ai_math_recommend' / 'apps' / 'api'))
from app.publication_guard import postgres_guards_valid

url = os.environ['AI_MATH_GUARD_BENCH_DB']
parsed = make_url(url)
assert (parsed.drivername, parsed.host, parsed.port, parsed.username, parsed.password, parsed.database, dict(parsed.query)) == (
    'postgresql+psycopg', '127.0.0.1', 25436, 'l184', None, 'aimath_l184_routes_ec_v2', {})
output = Path(__file__).with_name('public-guard-owner-race-v1.json')
assert not output.exists()
engine = create_engine(url)
with engine.connect() as held:
    assert held.execute(text('show cluster_name')).scalar_one() == 'l184-immutable-v1'
    assert Path(held.execute(text('show data_directory')).scalar_one()).resolve() == Path(
        r'D:\l184-postgresql-isolated-v1\cluster-v36').resolve()
    assert postgres_guards_valid(held)
    with engine.connect() as owner:
        transaction = owner.begin()
        try:
            owner.execute(text("SET LOCAL lock_timeout='250ms'"))
            try:
                owner.execute(text('CREATE OR REPLACE FUNCTION ai_math_append_only_reject() RETURNS trigger '
                                   'LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END $$'))
                result = 'owner_replace_succeeded_before_rollback'
            except DBAPIError:
                result = 'owner_replace_blocked'
        finally:
            transaction.rollback()
    held.rollback()
with engine.connect() as conn:
    assert postgres_guards_valid(conn)
record = {'result': result, 'operation_rolled_back': True, 'guard_rechecked_afterward': True,
          'scope': 'synthetic PostgreSQL; database owner; no API request'}
output.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(record, ensure_ascii=False))
engine.dispose()
