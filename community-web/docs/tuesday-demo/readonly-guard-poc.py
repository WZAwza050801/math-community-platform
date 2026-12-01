"""Disposable PostgreSQL-only privilege and concurrent-lock experiment."""
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

url = os.environ['AI_MATH_READONLY_POC_DB']
parsed = make_url(url)
assert (parsed.drivername, parsed.host, parsed.port, parsed.username, parsed.password, parsed.database, dict(parsed.query)) == (
    'postgresql+psycopg', '127.0.0.1', 25437, 'l184', None, 'aimath_readonly_poc_v1', {})
output = Path(__file__).with_name('readonly-guard-poc-v1.json')
assert not output.exists()
engine = create_engine(url)
with engine.connect() as conn:
    assert conn.execute(text('show cluster_name')).scalar_one() == 'l184-readonly-guard-v1'
    assert Path(conn.execute(text('show data_directory')).scalar_one()).resolve() == Path(
        r'D:\l184-postgresql-isolated-v1\cluster-v37').resolve()
    assert inspect(conn).get_table_names() == []

tables = ('card_versions', 'card_review_bindings', 'public_card_revisions', 'public_card_withdrawals')
with engine.begin() as conn:
    conn.execute(text('CREATE ROLE readonly_guard_owner_v1 NOLOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOINHERIT'))
    conn.execute(text('CREATE ROLE readonly_guard_reader_v1 LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOINHERIT'))
    conn.execute(text('CREATE ROLE readonly_guard_outsider_v1 LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOINHERIT'))
    for table in tables:
        conn.execute(text(f'CREATE TABLE public.{table} (id integer primary key, secret text)'))
        conn.execute(text(f'ALTER TABLE public.{table} OWNER TO readonly_guard_owner_v1'))
    conn.execute(text('CREATE FUNCTION public.readonly_guard_poc_v1() RETURNS void '
                      'LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN '
                      'LOCK TABLE public.card_versions, public.card_review_bindings, '
                      'public.public_card_revisions, public.public_card_withdrawals '
                      'IN ROW EXCLUSIVE MODE NOWAIT; END $$'))
    conn.execute(text('ALTER FUNCTION public.readonly_guard_poc_v1() OWNER TO readonly_guard_owner_v1'))
    conn.execute(text('REVOKE ALL ON FUNCTION public.readonly_guard_poc_v1() FROM PUBLIC'))
    conn.execute(text('GRANT USAGE ON SCHEMA public TO readonly_guard_reader_v1,readonly_guard_outsider_v1'))
    conn.execute(text('GRANT EXECUTE ON FUNCTION public.readonly_guard_poc_v1() TO readonly_guard_reader_v1'))

reader = create_engine(parsed.set(username='readonly_guard_reader_v1'))
outsider = create_engine(parsed.set(username='readonly_guard_outsider_v1'))
with reader.connect() as held:
    assert held.execute(text('SELECT current_user,session_user')).one() == ('readonly_guard_reader_v1', 'readonly_guard_reader_v1')
    permissions = held.execute(text("SELECT has_table_privilege(current_user, 'public.card_review_bindings', 'SELECT'), "
                                    "has_table_privilege(current_user, 'public.card_review_bindings', 'INSERT'), "
                                    "has_table_privilege(current_user, 'public.card_review_bindings', 'MAINTAIN')")).one()
    assert tuple(permissions) == (False, False, False)
    held.execute(text('SELECT public.readonly_guard_poc_v1()'))
    locks = held.execute(text("SELECT c.relname FROM pg_locks l JOIN pg_class c ON c.oid=l.relation "
                              "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE l.pid=pg_backend_pid() "
                              "AND n.nspname='public' AND l.mode='RowExclusiveLock' AND l.granted")).scalars().all()
    assert set(tables) <= set(locks)
    with engine.connect() as owner:
        transaction = owner.begin()
        try:
            owner.execute(text("SET LOCAL lock_timeout='250ms'"))
            try:
                owner.execute(text('ALTER TABLE public.card_review_bindings ADD COLUMN synthetic integer'))
                raise AssertionError('concurrent DDL was not blocked')
            except DBAPIError:
                pass
        finally:
            transaction.rollback()
    held.rollback()

for database, statement in ((reader, 'SELECT * FROM public.card_review_bindings'),
                            (reader, "INSERT INTO public.card_review_bindings VALUES (1,'secret')"),
                            (reader, 'ALTER TABLE public.card_review_bindings ADD COLUMN synthetic integer'),
                            (outsider, 'SELECT public.readonly_guard_poc_v1()')):
    with database.connect() as conn:
        try:
            conn.execute(text(statement))
            raise AssertionError('unexpected privilege')
        except DBAPIError:
            conn.rollback()

record = {'private_table_select_insert_maintain': list(permissions), 'all_four_table_locks': True,
          'concurrent_ddl_blocked': True, 'reader_direct_read_write_ddl_denied': True,
          'outsider_helper_execute_denied': True, 'owner_is_nologin_non_superuser': True,
          'scope': 'new local PostgreSQL 17.12 cluster; synthetic objects and roles only'}
output.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(record, ensure_ascii=False))
reader.dispose()
outsider.dispose()
engine.dispose()
