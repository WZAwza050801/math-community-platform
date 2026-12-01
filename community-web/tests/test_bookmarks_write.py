import concurrent.futures
import re
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'bookmarks.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-bookmark-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    return client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'}).json()


def bearer(auth):
    return {'Authorization': 'Bearer ' + auth['token']}


def test_groups_are_private_normalized_and_have_fixed_default(client):
    assert client.get('/api/v1/me/bookmark-groups').status_code == 401
    a = login(client, 'lin.an@campus.example')
    assert client.post('/api/v1/me/bookmark-groups', json={'name': '研究'}).status_code == 403
    auth = bearer(a)
    assert client.get('/api/v1/me/bookmark-groups', headers=auth).json()['items'] == [{'id': 'default', 'name': '默认'}]
    group = client.post('/api/v1/me/bookmark-groups', json={'name': 'ＡＢＣ'}, headers=auth).json()
    assert client.post('/api/v1/me/bookmark-groups', json={'name': 'abc'}, headers=auth).status_code == 409
    assert client.post('/api/v1/me/bookmark-groups', json={'name': '默认'}, headers=auth).status_code == 422
    assert client.patch('/api/v1/me/bookmark-groups/default', json={'name': '其他'}, headers=auth).status_code == 422
    assert client.delete('/api/v1/me/bookmark-groups/default', headers=auth).status_code == 422
    b = login(client, 'qiao.bei@outside.example')
    assert client.patch('/api/v1/me/bookmark-groups/' + group['id'], json={'name': '他人'}, headers=bearer(b)).status_code == 404
    assert client.get('/api/v1/me/bookmark-groups', headers=bearer(b)).json()['items'] == [{'id': 'default', 'name': '默认'}]


def test_save_move_delete_group_and_hidden_topic(client):
    auth = bearer(login(client, 'lin.an@campus.example'))
    group = client.post('/api/v1/me/bookmark-groups', json={'name': '几何'}, headers=auth).json()['id']
    endpoint = '/api/v1/me/bookmarks/102'
    assert client.put(endpoint, json={'groupId': group}, headers=auth).json() == {'saved': True, 'groupId': group}
    assert client.put(endpoint, json={}, headers=auth).json()['groupId'] == group
    assert client.delete('/api/v1/me/bookmark-groups/' + group, headers=auth).json() == {'deleted': True}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT group_id FROM topic_bookmarks WHERE user_id='user-a' AND topic_id=102").fetchone()[0] == 'default'
        db.execute("UPDATE topics SET visibility='private' WHERE id=102")
    assert client.put(endpoint, json={}, headers=auth).status_code == 404
    assert client.delete(endpoint, headers=auth).json() == {'saved': False}
    assert client.delete(endpoint, headers=auth).json() == {'saved': False}


def test_cross_account_group_and_concurrent_delete_move(client):
    a = bearer(login(client, 'lin.an@campus.example'))
    group = client.post('/api/v1/me/bookmark-groups', json={'name': '代数'}, headers=a).json()['id']
    b = bearer(login(client, 'qiao.bei@outside.example'))
    assert client.put('/api/v1/me/bookmarks/102', json={'groupId': group}, headers=b).status_code == 409
    assert client.put('/api/v1/me/bookmarks/102', json={}, headers=a).status_code == 200
    barrier = threading.Barrier(2)
    def move():
        barrier.wait()
        return client.put('/api/v1/me/bookmarks/102', json={'groupId': group}, headers=a).status_code
    def delete():
        barrier.wait()
        return client.delete('/api/v1/me/bookmark-groups/' + group, headers=a).status_code
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        moved = pool.submit(move)
        deleted = pool.submit(delete)
        assert moved.result() in (200, 409) and deleted.result() == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT group_id FROM topic_bookmarks WHERE user_id='user-a' AND topic_id=102").fetchone()[0] == 'default'
        assert not db.execute('PRAGMA foreign_key_check').fetchall()


def test_group_count_and_name_limits(client):
    auth = bearer(login(client, 'lin.an@campus.example'))
    assert client.post('/api/v1/me/bookmark-groups', json={'name': '数' * 33}, headers=auth).status_code == 422
    for i in range(20):
        assert client.post('/api/v1/me/bookmark-groups', json={'name': f'分组 {i}'}, headers=auth).status_code == 200
    assert client.post('/api/v1/me/bookmark-groups', json={'name': '再建一组'}, headers=auth).status_code == 422


def test_web_forms_apply_csrf_and_preserve_discussion_window(client):
    login(client, 'lin.an@campus.example')
    discussion = client.get('/discussions/102?postNumber=3')
    token = re.search(r'<input type="hidden" name="csrf" value="([^"]+)">', discussion.text).group(1)
    path = '/discussions/102/bookmark'
    assert client.post(path, data={'action': 'save', 'csrf': 'bad'}).status_code == 403
    saved = client.post(path, data={'action': 'save', 'csrf': token, 'returnTo': '/discussions/102?postNumber=3'}, follow_redirects=False)
    assert saved.status_code == 303 and saved.headers['location'] == '/discussions/102?postNumber=3'
    assert '取消收藏' in client.get(saved.headers['location']).text
    page = client.get('/account/bookmarks')
    assert page.headers['cache-control'] == 'private, no-store' and '默认' in page.text
    created = client.post('/account/bookmarks/groups', data={'csrf': token, 'action': 'create', 'name': '数论'}, follow_redirects=False)
    assert created.status_code == 303
    page = client.get(created.headers['location'])
    group = re.search(r'<input type="hidden" name="groupId" value="([^"]+)">', page.text).group(1)
    move = client.post('/account/bookmarks/topics/102', data={'csrf': token, 'action': 'move', 'groupId': group}, follow_redirects=False)
    assert move.status_code == 303
    assert client.post('/account/bookmarks/groups', data={'csrf': token, 'action': 'delete', 'groupId': group}, follow_redirects=False).status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT group_id FROM topic_bookmarks WHERE user_id='user-a' AND topic_id=102").fetchone()[0] == 'default'
