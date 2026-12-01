import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'mention.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'mention-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def _login(client):
    result = client.post('/api/v1/auth/login', json={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    return {'Authorization': 'Bearer ' + result.json()['token']}


def test_candidates_are_public_minimal_bounded_and_private_to_session(client):
    assert client.get('/api/v1/user-suggestions', params={'q': '林'}).status_code == 401
    headers = _login(client)
    response = client.get('/api/v1/user-suggestions', params={'q': '林'}, headers=headers)
    assert response.status_code == 200 and response.headers['cache-control'] == 'private, no-store'
    assert response.json() == {'items': [{'handle': 'lin-an', 'nickname': '林安'}]}
    assert client.get('/api/v1/user-suggestions', params={'q': '%'}, headers=headers).json() == {'items': []}
    assert client.get('/api/v1/user-suggestions', params={'q': ''}, headers=headers).status_code == 422
    assert client.get('/api/v1/user-suggestions', params={'q': 'x' * 41}, headers=headers).status_code == 422


@pytest.mark.parametrize('blocked', ['viewer', 'target', 'closed'])
def test_candidates_exclude_closed_and_both_block_directions(client, blocked):
    headers = _login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if blocked == 'closed':
            db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-a'")
        else:
            ids = ('user-b', 'user-a') if blocked == 'viewer' else ('user-a', 'user-b')
            db.execute('INSERT INTO blocks(blocker_id,blocked_id) VALUES (?,?)', ids)
    assert client.get('/api/v1/user-suggestions', params={'q': 'lin'}, headers=headers).json() == {'items': []}
