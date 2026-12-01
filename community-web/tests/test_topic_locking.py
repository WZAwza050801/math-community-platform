import concurrent.futures
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'locking.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-topic-locking-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def version(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        return db.execute('SELECT version FROM topics WHERE id=102').fetchone()[0]


def test_lock_permission_replay_and_reply(client):
    staff = login(client, 's1@campus.example')
    user = login(client, 'qiao.bei@outside.example')
    endpoint = '/api/v1/staff/discussions/102/actions'
    body = {'action': 'lock', 'reason': '需要整理讨论', 'expectedVersion': version(client), 'intentId': 'lock-topic-test-001'}
    client.cookies.clear()
    assert client.post(endpoint, json=body).status_code == 401
    assert client.post(endpoint, json=body, headers=user).status_code == 403
    result = client.post(endpoint, json=body, headers=staff)
    assert result.status_code == 200
    assert client.post(endpoint, json=body, headers=staff).json() == result.json()
    assert client.post(endpoint, json={**body, 'reason': 'changed'}, headers=staff).status_code == 409
    reply = client.post('/api/v1/discussions/102/replies', headers=user,
                        json={'sourceMarkdown': '不应发表', 'intentId': 'locked-reply-test-001'})
    assert reply.status_code == 409
    assert '该主题已锁定' in client.get('/discussions/102').text
    unlocked = client.post(endpoint, json={'action': 'unlock', 'reason': '', 'expectedVersion': result.json()['version'],
                                           'intentId': 'unlock-topic-test-001'}, headers=staff)
    assert unlocked.status_code == 200
    assert client.post('/api/v1/discussions/102/replies', headers=user,
                       json={'sourceMarkdown': '解锁后回复', 'intentId': 'unlocked-reply-test-001'}).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT action,reason FROM topic_moderation_actions ORDER BY id').fetchall() == [('lock', '需要整理讨论'), ('unlock', '')]


def test_stale_lock_does_not_write_audit(client):
    staff = login(client, 's1@campus.example')
    result = client.post('/api/v1/staff/discussions/102/actions', headers=staff,
                         json={'action': 'lock', 'reason': '', 'expectedVersion': version(client) - 1,
                               'intentId': 'stale-lock-test-001'})
    assert result.status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM topic_moderation_actions').fetchone()[0] == 0
    invalid = client.post('/api/v1/staff/discussions/102/actions', headers=staff,
                          json={'action': [], 'reason': '', 'expectedVersion': 1, 'intentId': 'invalid-lock-action-001'})
    assert invalid.status_code == 422


def test_successful_reply_can_be_replayed_after_lock(client):
    user = login(client, 'qiao.bei@outside.example')
    payload = {'sourceMarkdown': '已经成功的回复', 'intentId': 'reply-before-lock-001'}
    before = client.post('/api/v1/discussions/102/replies', headers=user, json=payload)
    assert before.status_code == 200
    staff = login(client, 's1@campus.example')
    locked = client.post('/api/v1/staff/discussions/102/actions', headers=staff,
                         json={'action': 'lock', 'reason': '', 'expectedVersion': version(client),
                               'intentId': 'lock-after-reply-001'})
    assert locked.status_code == 200
    assert client.post('/api/v1/discussions/102/replies', headers=user, json=payload).json() == before.json()


def test_lock_reply_race_serializes(client):
    user = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
    initial = version(client)
    barrier = threading.Barrier(2)
    def lock():
        barrier.wait()
        return client.post('/api/v1/staff/discussions/102/actions', headers=staff,
                           json={'action': 'lock', 'reason': '', 'expectedVersion': initial, 'intentId': 'race-lock-001'})
    def reply():
        barrier.wait()
        return client.post('/api/v1/discussions/102/replies', headers=user,
                           json={'sourceMarkdown': '并发回复', 'intentId': 'race-reply-001'})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        lock_future, reply_future = pool.submit(lock), pool.submit(reply)
        result = (lock_future.result().status_code, reply_future.result().status_code)
    assert result in {(200, 409), (409, 200)}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM topic_moderation_actions').fetchone()[0] == (1 if result[0] == 200 else 0)


def test_staff_page_private_and_cookie_csrf(client):
    staff = login(client, 's1@campus.example')
    page = client.get('/staff/discussions/102', headers=staff)
    assert page.status_code == 200 and '操作记录' in page.text
    assert 'private' in page.headers['cache-control']
    assert client.post('/staff/discussions/102/actions', data={'action': 'lock', 'reason': 'private reason',
                       'expectedVersion': str(version(client)), 'intentId': 'web-lock-intent-001'}).status_code == 403
    user = login(client, 'qiao.bei@outside.example')
    assert client.get('/staff/discussions/102', headers=user).status_code == 403


def test_transaction_rechecks_staff_role(client):
    from site_app.db import connect
    from site_app.errors import ApiError
    from site_app.writes import _moderate_topic_action, _run
    staff = login(client, 's1@campus.example')
    with connect(client.app.state.settings.db_path) as db:
        stale_user = db.execute("SELECT * FROM users WHERE email='s1@campus.example'").fetchone()
        db.execute("UPDATE users SET roles='[]' WHERE email='s1@campus.example'")
        db.commit()
        with pytest.raises(ApiError) as exc:
            _run(db, lambda: _moderate_topic_action(db, stale_user, 102, {
                'action': 'lock', 'reason': '', 'expectedVersion': version(client), 'intentId': 'revoked-staff-role-001'}))
        assert exc.value.status == 403
    assert client.post('/api/v1/staff/discussions/102/actions', headers=staff, json={
        'action': 'lock', 'reason': '', 'expectedVersion': version(client), 'intentId': 'revoked-staff-role-002'}).status_code == 403


def test_old_database_upgrade_preserves_existing_topic(tmp_path):
    from site_app.db import SCHEMA, connect, init_db
    db_path = tmp_path / 'old.sqlite'
    with connect(db_path) as db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO topics (id,community_id,title,author_id,state,visibility,views_known,version) "
                   "VALUES (42,'old','legacy','old-user','published','public',0,7)")
        db.commit()
    init_db(db_path)
    init_db(db_path)
    with connect(db_path) as db:
        row = db.execute('SELECT title,version,reply_locked_at FROM topics WHERE id=42').fetchone()
        assert tuple(row) == ('legacy', 7, None)
        assert db.execute('SELECT COUNT(*) FROM topic_moderation_actions').fetchone()[0] == 0


@pytest.mark.parametrize('conflict', ['column', 'table'])
def test_incompatible_old_schema_is_not_overwritten(tmp_path, conflict):
    from site_app.db import SCHEMA, connect, init_db
    db_path = tmp_path / 'conflict.sqlite'
    with connect(db_path) as db:
        db.executescript(SCHEMA)
        if conflict == 'column':
            db.execute('ALTER TABLE topics ADD COLUMN reply_locked_at INTEGER NOT NULL DEFAULT 0')
        else:
            db.execute('CREATE TABLE topic_moderation_actions (id INTEGER PRIMARY KEY, note TEXT)')
            db.execute("INSERT INTO topic_moderation_actions(note) VALUES ('keep')")
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(db_path)
    with connect(db_path) as db:
        if conflict == 'column':
            assert next(row for row in db.execute('PRAGMA table_info(topics)') if row['name'] == 'reply_locked_at')['type'] == 'INTEGER'
        else:
            assert db.execute('SELECT note FROM topic_moderation_actions').fetchone()['note'] == 'keep'
            assert 'reply_locked_at' not in {row['name'] for row in db.execute('PRAGMA table_info(topics)')}
