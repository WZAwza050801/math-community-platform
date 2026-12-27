"""Regression checks for campus traffic, browser writes, SQL fan-out and cold recovery."""
import asyncio
from contextlib import closing
from hashlib import sha256
import sqlite3
from zipfile import ZipFile

import pytest

from ops.staging.campus_bundle import FILES, bundle, restore
from ops.staging.snapshot import TABLES
from site_app import trial_traffic
from test_trial_corrections import editions
from test_trial_catalog_reading import reading
from test_expert_review import desk

ORIGIN = 'https://trial.example.invalid'


def test_campus_browser_boundaries(editions, monkeypatch):
    client, _ = editions
    for path in ('/login', '/api/v1/auth/login', '/register', '/contact'):
        for headers in ({'origin':'https://other.invalid'}, {'origin':'null'},
                        {'sec-fetch-site':'cross-site'}, {'sec-fetch-site':'same-site'},
                        [('origin', ORIGIN), ('origin', ORIGIN)]):
            response = client.post(path, headers=headers)
            assert response.status_code == 403 and '请在本站页面提交' in response.text
            assert 'no-store' in response.headers['cache-control']
    # Use a route without a write handler to verify which requests reach the router.
    client.cookies.set('session', 'member')
    alternate = 'https://192.0.2.1:18444'
    assert client.post('/problems',headers={'origin':alternate}).status_code == 403
    monkeypatch.setenv('PROBLEM_TRIAL_ALTERNATE_ORIGIN', alternate)
    for headers in ({}, {'origin': ORIGIN, 'sec-fetch-site':'same-origin'}, {'origin':alternate}):
        assert client.post('/problems', headers=headers).status_code == 405
    response = client.get('/problems', headers={'sec-fetch-site':'cross-site'})
    assert response.status_code == 200
    assert response.headers['cross-origin-resource-policy'] == 'same-origin'
    assert 'payment=()' in response.headers['permissions-policy']
    assert 'no-store' in response.headers['cache-control']


def test_sqlite_busy_returns_private_retry(editions, monkeypatch):
    client, _ = editions
    client.cookies.set('session', 'member')
    def busy(*args, **kwargs):
        error = sqlite3.OperationalError('private diagnostic')
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise error
    monkeypatch.setattr('site_app.main.home_payload', busy)
    response = client.get('/')
    assert response.status_code == 503
    assert response.headers['retry-after'] == '2'
    assert 'no-store' in response.headers['cache-control'] and 'diagnostic' not in response.text


def test_overlapping_visits_use_one_writer_and_keep_days_separate(tmp_path, monkeypatch):
    path = tmp_path/'counts.sqlite'
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE trial_daily_traffic(day TEXT PRIMARY KEY, visitors INT, views INT)')
    counter = trial_traffic.PageCounter(path)
    calls = []
    increment = trial_traffic._increment
    def record(*args):
        calls.append(1)
        increment(*args)
    monkeypatch.setattr(trial_traffic, '_increment', record)
    async def load():
        async with counter.writer:
            jobs = [asyncio.create_task(counter.add(str(i % 2), i < 6)) for i in range(40)]
            await asyncio.sleep(0)
        assert all(await asyncio.gather(*jobs))
    asyncio.run(load())
    assert len(calls) == 2 and not counter.pending
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('SELECT * FROM trial_daily_traffic ORDER BY day').fetchall() == [('0',3,20),('1',3,20)]


def test_wal_and_alias_resolution_once_per_request(desk, monkeypatch):
    client, folder = desk
    with closing(sqlite3.connect(folder/'index.sqlite')) as db, db:
        assert db.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
        uid = db.execute('SELECT uid FROM trial_releases LIMIT 1').fetchone()[0]
        db.execute('INSERT INTO problem_aliases VALUES(?,?)', ('Straße-7',uid))
    statements = []
    connect = sqlite3.connect
    def watched(*args,**kwargs):
        conn = connect(*args, **kwargs)
        conn.set_trace_callback(lambda s: statements.append(s) if 'from problem_aliases' in s.lower() else None)
        return conn
    monkeypatch.setattr(sqlite3, 'connect', watched)
    response = client.get('/search?scope=problem&q=STRASSE-7', headers={'cookie':'session=reader'})
    assert response.status_code==200 and '/problems/'+uid in response.text
    # Two lookups for the selected detail are separate from ranking the whole index.
    assert sum('SELECT problem_uid, alias' in s for s in statements) == 1
    assert not any('WHERE problem_uid' in s and 'ORDER BY alias' not in s for s in statements)


@pytest.fixture
def dataset(tmp_path):
    source = tmp_path/'data'
    source.mkdir()
    for name in FILES:
        path = source/name
        if name.endswith('.json'):
            path.write_bytes(b'{}')
        else:
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE fixture(value)')
    dbpath = source/'index.sqlite'
    with closing(sqlite3.connect(dbpath)) as db,db:
        for table in TABLES:
            db.execute(f'CREATE TABLE {table}(id)')
        db.execute('CREATE TABLE trial_release_config(id,selection_sha)')
        db.execute('CREATE TABLE expert_tasks(snapshot)')
        digest = sha256(b'{}').hexdigest()
        db.execute('INSERT INTO trial_release_config VALUES (1,?)',(digest,))
        db.execute('INSERT INTO expert_tasks VALUES (?)',(digest,))
    return dbpath


def test_snapshot_includes_committed_wal_and_preserves_source(dataset,tmp_path):
    target = tmp_path/'example.sqlite'
    restored = tmp_path/'recovered'
    with closing(sqlite3.connect(dataset)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('INSERT INTO posts VALUES(1)')
        db.commit()
        db.execute('INSERT INTO posts VALUES(2)')
        bundle(dataset,target,'b'*40)
        db.commit()
        assert restore(target,restored) == 'b'*40
        assert db.execute('SELECT count(*) FROM posts').fetchone()[0] == 2
    with closing(sqlite3.connect(restored/'index.sqlite')) as db:
        assert db.execute('SELECT * FROM posts').fetchall() == [(1,)]
    assert set(p.name for p in restored.iterdir()) == set(FILES) | {'index.sqlite'}
    with pytest.raises(FileExistsError):
        restore(target,dataset.parent)
    with pytest.raises(FileExistsError):
        bundle(dataset,target,'b'*40)


def test_restore_rejects_invalid_pairs(dataset,tmp_path):
    target = tmp_path/'example.sqlite'
    out = tmp_path/'new'
    bundle(dataset,target,'c'*40)
    original = target.read_bytes()
    target.write_bytes(original[:-1])
    with pytest.raises(ValueError,match='mismatch'):
        restore(target,out)
    assert not out.exists()
    target.write_bytes(original)
    with ZipFile(target.with_suffix('.campus.zip'),'a') as packet:
        packet.writestr('../unexpected',b'')
    with pytest.raises(ValueError,match='members'):
        restore(target,out)
    assert not out.exists() and not (tmp_path/'unexpected').exists()


def test_companion_mismatch_retains_standalone_snapshot(dataset,tmp_path):
    target = tmp_path/'example.sqlite'
    dataset.with_name('selection.json').write_bytes(b'{"v":2}')
    with pytest.raises(ValueError,match='selection'):
        bundle(dataset,target,'d'*40)
    assert target.is_file() and not target.with_suffix('.campus.zip').exists()


def test_new_cursor_rechecks_visibility_after_concurrent_commit(tmp_path):
    from types import SimpleNamespace
    from site_app.main import _campus_listing

    path = tmp_path/'queue.sqlite'
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=SimpleNamespace(db_path=path))))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE visibility(allowed INT)')
        db.execute('CREATE TABLE cursors(allowed INT)')
        db.execute('INSERT INTO visibility VALUES(1)')
    seen = []
    def listing(conn):
        allowed = conn.execute('SELECT allowed FROM visibility').fetchone()[0]
        seen.append(allowed)
        if len(seen) == 1:
            with closing(sqlite3.connect(path)) as writer, writer:
                writer.execute('UPDATE visibility SET allowed=0')
        conn.execute('INSERT INTO cursors VALUES(?)', (allowed,))
        return allowed

    assert _campus_listing(request, listing) == 0
    assert seen == [1,0]
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('SELECT * FROM cursors').fetchall() == [(0,)]
