import html
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'bookmark-list.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-bookmark-list-secret')
    with TestClient(create_app()) as instance:
        login = instance.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
        instance.get('/api/v1/me/bookmark-groups', headers={'Authorization': 'Bearer ' + login['token']})
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            for i in range(25):
                db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                    last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind)
                    SELECT ?,community_id,?,author_id,'published','public','2026-11-28T00:00:00Z',
                    ?,0,1,0,0,1,'discussion' FROM topics WHERE id=102""",
                    (300+i, f'私有列表合成 {300+i}', f'2026-11-{1+i%28:02}T00:00:00Z'))
                db.execute("INSERT INTO topic_bookmarks VALUES ('user-a',?,'default','2026-11-28T00:00:00Z')", (300+i,))
        yield instance


def test_api_filters_pages_and_rechecks_visibility(client):
    params = {'q': '合成', 'sort': 'new', 'group': 'default', 'limit': 20}
    first = client.get('/api/v1/me/bookmarks', params=params)
    assert first.status_code == 200 and first.headers['cache-control'] == 'private, no-store'
    data = first.json()
    assert [item['id'] for item in data['items']] == list(range(300, 320)) and data['nextCursor']
    cursor = data['nextCursor']
    assert client.get('/api/v1/me/bookmarks', params={**params, 'sort': 'activity', 'cursor': cursor}).status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=320")
    second = client.get('/api/v1/me/bookmarks', params={**params, 'cursor': cursor}).json()
    assert [item['id'] for item in second['items']] == [321, 322, 323, 324]
    assert '私有列表合成 320' not in str(second) and 'total' not in second
    assert client.get('/api/v1/me/bookmarks', params={'q': '合成 324'}).json()['items'][0]['id'] == 324
    assert client.get('/api/v1/me/bookmarks', params={'sort': 'activity', 'limit': 1}).json()['items'][0]['id'] == 324
    assert client.get('/api/v1/me/bookmarks', params={'sort': 'saved', 'limit': 1}).json()['items'][0]['id'] == 300
    assert client.get('/api/v1/me/bookmarks', params={'sort': 'bad'}).status_code == 422
    assert client.get('/api/v1/me/bookmarks', params={'cursor': 'A' * 4097}).status_code == 409
    assert client.get('/api/v1/me/bookmarks', params={'group': 'other'}).status_code == 404
    client.post('/api/v1/auth/login', json={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    assert client.get('/api/v1/me/bookmarks', params={**params, 'cursor': cursor}).status_code == 409


def test_web_pagination_and_expired_recovery(client):
    page = client.get('/account/bookmarks', params={'q': '合成', 'sort': 'new', 'group': 'default'})
    assert page.status_code == 200
    href = html.unescape(re.search(r'href="([^"]+)"[^>]*data-bookmarks-next', page.text).group(1))
    assert 'group=default' in href and 'sort=new' in href
    next_page = client.get(href)
    assert next_page.status_code == 200 and '私有列表合成 324' in next_page.text
    expired = client.get('/account/bookmarks', params={'q': '合成', 'sort': 'new', 'cursor': 'bad'})
    assert expired.status_code == 409 and '重新查询' in expired.text


def test_deleted_group_with_cursor_can_refresh_to_all_groups(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO bookmark_groups VALUES ('user-a','temporary','临时','临时','2026-01-01')")
        db.execute("UPDATE topic_bookmarks SET group_id='temporary' WHERE user_id='user-a'")
    first = client.get('/api/v1/me/bookmarks', params={'group': 'temporary', 'sort': 'new'}).json()
    cursor = first['nextCursor']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topic_bookmarks SET group_id='default' WHERE user_id='user-a'")
        db.execute("DELETE FROM bookmark_groups WHERE user_id='user-a' AND id='temporary'")
    api = client.get('/api/v1/me/bookmarks', params={'group': 'temporary', 'sort': 'new', 'cursor': cursor})
    assert api.status_code == 409
    page = client.get('/account/bookmarks', params={'group': 'temporary', 'sort': 'new', 'cursor': cursor})
    assert page.status_code == 409
    refresh = html.unescape(re.search(r'class="state error"><a href="([^"]+)"', page.text).group(1))
    assert 'group=' not in refresh and client.get(refresh).status_code == 200
