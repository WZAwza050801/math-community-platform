import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'follow.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-follow-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return response.json()


def test_api_auth_csrf_idempotence_and_account_isolation(client):
    url = '/api/v1/me/follows/communities/number-theory'
    assert client.put(url).status_code == 401
    a = login(client, 'lin.an@campus.example')
    assert client.put(url).status_code == 403
    assert client.put(url, headers={'X-CSRF-Token': a['csrf']}).json() == {'following': True}
    assert client.put(url, headers={'X-CSRF-Token': a['csrf']}).json() == {'following': True}
    assert '取消关注专题' in client.get('/communities/number-theory').text
    b = login(client, 'qiao.bei@outside.example')
    assert '取消关注专题' not in client.get('/communities/number-theory').text
    assert client.delete(url, headers={'X-CSRF-Token': b['csrf']}).json() == {'following': False}
    assert client.delete(url, headers={'Authorization': 'Bearer ' + a['token']}).json() == {'following': False}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM community_follows').fetchone()[0] == 0


def test_user_follow_checks_block_closed_and_self(client):
    a = login(client, 'lin.an@campus.example')
    headers = {'Authorization': 'Bearer ' + a['token']}
    assert client.put('/api/v1/me/follows/users/lin-an', headers=headers).status_code == 422
    assert client.put('/api/v1/me/follows/users/qiao-bei', headers=headers).json() == {'following': True}
    # W8-09 起带登录身份的页面统一为 private, no-store（比裸 no-store 更严），断言只关心「不可公开缓存」。
    assert 'no-store' in client.get('/users/qiao-bei').headers['cache-control']
    assert '取消关注用户' in client.get('/users/qiao-bei').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO blocks (blocker_id, blocked_id) VALUES ('user-b','user-a')")
    assert client.delete('/api/v1/me/follows/users/qiao-bei', headers=headers).json() == {'following': False}
    assert client.put('/api/v1/me/follows/users/qiao-bei', headers=headers).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM blocks')
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-b'")
    assert client.put('/api/v1/me/follows/users/qiao-bei', headers=headers).status_code == 404
    assert client.delete('/api/v1/me/follows/users/qiao-bei', headers=headers).json() == {'following': False}


def test_form_uses_csrf_and_no_private_community_disclosure(client):
    login(client, 'lin.an@campus.example')
    page = client.get('/communities/number-theory')
    token = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    path = '/communities/number-theory/follow'
    assert client.post(path, data={'csrf': 'bad', 'action': 'follow'}).status_code == 403
    response = client.post(path, data={'csrf': token, 'action': 'follow'}, follow_redirects=False)
    assert response.status_code == 303 and response.headers['location'] == '/communities/number-theory'
    assert response.headers['cache-control'] == 'private, no-store'
    assert '取消关注专题' in client.get(response.headers['location']).text
    assert client.post(path, data={'csrf': token, 'action': 'bad'}).status_code == 422
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET visibility='private' WHERE slug='number-theory'")
    assert client.put('/api/v1/me/follows/communities/number-theory', headers={'X-CSRF-Token': token}).status_code == 404
    assert client.delete('/api/v1/me/follows/communities/number-theory', headers={'X-CSRF-Token': token}).json() == {'following': False}
