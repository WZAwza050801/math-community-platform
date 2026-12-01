import concurrent.futures
import json
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'placement.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-topic-placement-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    return {'Authorization': 'Bearer ' + result.json()['token']}


def topic_version(client, topic_id):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        return db.execute('SELECT version FROM topics WHERE id=?', (topic_id,)).fetchone()[0]


def test_staff_pin_and_unpin_uses_existing_community_order(client):
    staff = login(client, 's1@campus.example')
    user = login(client, 'qiao.bei@outside.example')
    endpoint = '/api/v1/staff/discussions/102/actions'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        initial = json.loads(db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0])
    assert 102 not in initial
    body = {'action': 'pin', 'reason': '置顶说明', 'expectedVersion': topic_version(client, 102), 'intentId': 'pin-topic-test-001'}
    assert client.post(endpoint, json=body, headers=user).status_code == 403
    result = client.post(endpoint, json=body, headers=staff)
    assert result.status_code == 200
    assert client.post(endpoint, json=body, headers=staff).json() == result.json()
    assert client.post('/api/v1/staff/discussions/101/actions', json=body, headers=staff).status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert json.loads(db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0]) == initial + [102]
    board = client.get('/api/v1/communities/number-theory').json()
    assert sum(item['id'] == 102 for item in board['pinned']) == 1
    assert all(item['id'] != 102 for item in board['items'])
    result = client.post(endpoint, headers=staff, json={'action': 'unpin', 'reason': '',
                         'expectedVersion': result.json()['version'], 'intentId': 'unpin-topic-test-001'})
    assert result.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert json.loads(db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0]) == initial


def test_exclude_hot_hides_topic_without_hiding_discussion(client):
    staff = login(client, 's1@campus.example')
    endpoint = '/api/v1/staff/discussions/102/actions'
    assert 102 in [item['id'] for item in client.get('/api/v1/home').json()['topTopics']]
    result = client.post(endpoint, headers=staff, json={'action': 'exclude_hot', 'reason': '',
                         'expectedVersion': topic_version(client, 102), 'intentId': 'exclude-hot-test-001'})
    assert result.status_code == 200
    assert 102 not in [item['id'] for item in client.get('/api/v1/home').json()['topTopics']]
    assert client.get('/api/v1/discussions/102').status_code == 200
    result = client.post(endpoint, headers=staff, json={'action': 'include_hot', 'reason': '',
                         'expectedVersion': result.json()['version'], 'intentId': 'include-hot-test-001'})
    assert result.status_code == 200
    assert 102 in [item['id'] for item in client.get('/api/v1/home').json()['topTopics']]


def test_concurrent_pins_preserve_both_and_withdrawal_hides_result(client):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        for topic_id in (900, 901):
            db.execute("INSERT INTO topics (id,community_id,title,author_id,state,visibility,views_known,version) "
                       "VALUES (?,'nt','pin fixture','user-a','published','public',0,1)", (topic_id,))
    barrier = threading.Barrier(2)
    def pin(topic_id):
        barrier.wait()
        return client.post(f'/api/v1/staff/discussions/{topic_id}/actions', headers=staff,
                           json={'action': 'pin', 'reason': '', 'expectedVersion': 1,
                                 'intentId': f'concurrent-pin-{topic_id}'})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        left, right = pool.submit(pin, 900), pool.submit(pin, 901)
        assert (left.result().status_code, right.result().status_code) == (200, 200)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        pinned = json.loads(db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0])
        assert pinned.count(900) == pinned.count(901) == 1
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=900")
    board = client.get('/api/v1/communities/number-theory').json()
    assert 900 not in [item['id'] for item in board['pinned']]
    assert 901 in [item['id'] for item in board['pinned']]


def test_pin_stale_version_and_unavailable_community_are_rejected(client):
    staff = login(client, 's1@campus.example')
    body = {'action': 'pin', 'reason': '', 'expectedVersion': topic_version(client, 102) - 1,
            'intentId': 'stale-pin-test-001'}
    assert client.post('/api/v1/staff/discussions/102/actions', headers=staff, json=body).status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET visibility='private' WHERE id='nt'")
    body['expectedVersion'] = topic_version(client, 102)
    body['intentId'] = 'hidden-community-pin-001'
    assert client.post('/api/v1/staff/discussions/102/actions', headers=staff, json=body).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM topic_moderation_actions').fetchone()[0] == 0


@pytest.mark.parametrize('bad_pins', ['invalid json', '{"x":1}', '[1,"2"]'])
def test_malformed_pin_data_is_not_overwritten(client, bad_pins):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET pinned_topic_ids=? WHERE id='nt'", (bad_pins,))
    response = client.post('/api/v1/staff/discussions/102/actions', headers=staff, json={
        'action': 'pin', 'reason': '', 'expectedVersion': topic_version(client, 102), 'intentId': 'bad-pins-test-001'})
    assert response.status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0] == bad_pins
        assert db.execute('SELECT COUNT(*) FROM topic_moderation_actions').fetchone()[0] == 0


def test_incompatible_hot_field_aborts_upgrade(tmp_path):
    from site_app.db import SCHEMA, connect, init_db
    db_path = tmp_path / 'old-conflict.sqlite'
    with connect(db_path) as db:
        db.executescript(SCHEMA)
        db.execute('ALTER TABLE topics ADD COLUMN exclude_from_hot TEXT')
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(db_path)
    with connect(db_path) as db:
        columns = {row['name']: row for row in db.execute('PRAGMA table_info(topics)')}
        assert columns['exclude_from_hot']['type'] == 'TEXT'
        assert 'reply_locked_at' not in columns


def test_existing_duplicate_pins_are_displayed_once(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET pinned_topic_ids='[102,102]' WHERE id='nt'")
    board = client.get('/api/v1/communities/number-theory').json()
    assert sum(item['id'] == 102 for item in board['pinned']) == 1
    assert all(item['id'] != 102 for item in board['items'])
