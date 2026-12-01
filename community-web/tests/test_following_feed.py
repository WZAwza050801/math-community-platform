import html
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'following.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-following-feed-secret')
    with TestClient(create_app()) as instance:
        a = instance.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("INSERT INTO community_follows VALUES ('user-a','nt','2026-01-01')")
            db.execute("INSERT INTO community_follows VALUES ('user-b','nt','2026-01-01')")
            db.execute("INSERT INTO user_follows VALUES ('user-a','user-b','2026-01-01')")
            db.execute("INSERT INTO bookmark_groups VALUES ('user-a','default','默认','默认','2026-01-01')")
            for i in range(25):
                db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                    last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind)
                    VALUES (?,'nt',?,'user-b','published','public','2026-11-28T00:00:00Z',
                    '2026-11-28T00:00:00Z',0,1,0,0,1,'discussion')""", (300+i, f'动态合成 {300+i}'))
            db.execute("INSERT INTO topic_bookmarks VALUES ('user-a',300,'default','2026-01-01')")
            db.execute("INSERT INTO topic_bookmarks VALUES ('user-a',301,'default','2026-02-01')")
        instance.auth_a = a
        yield instance


def test_scopes_sorting_and_old_feed_compatibility(client):
    assert client.get('/api/v1/me/feed').status_code == 200
    feed = client.get('/api/v1/me/following-feed', params={'scope': 'author', 'limit': 1})
    assert feed.status_code == 200 and feed.headers['cache-control'] == 'private, no-store'
    assert feed.json()['items'][0]['id'] == 300
    saved = client.get('/api/v1/me/following-feed', params={'scope': 'saved', 'sort': 'saved'}).json()
    assert [item['id'] for item in saved['items']] == [301, 300]
    assert all(item['groupName'] == '默认' for item in saved['items'])
    assert client.get('/api/v1/me/following-feed', params={'scope': 'author', 'sort': 'saved'}).status_code == 422
    assert client.get('/api/v1/me/following-feed', params={'scope': 'bad'}).status_code == 422
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-b'")
    assert client.get('/api/v1/me/following-feed', params={'scope': 'author'}).json()['items'] == []


def test_cursor_rechecks_unfollow_block_withdrawal_and_account(client):
    params = {'scope': 'author', 'community': 'number-theory', 'limit': 20}
    first = client.get('/api/v1/me/following-feed', params=params).json()
    assert [item['id'] for item in first['items']] == list(range(300, 320))
    cursor = first['nextCursor']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=320")
        db.execute("INSERT INTO blocks VALUES ('user-a','user-b')")
    blocked = client.get('/api/v1/me/following-feed', params={**params, 'cursor': cursor}).json()
    assert blocked['items'] == [] and '动态合成 320' not in str(blocked)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM blocks')
    second = client.get('/api/v1/me/following-feed', params={**params, 'cursor': cursor}).json()
    assert [item['id'] for item in second['items']] == [321, 322, 323, 324]
    assert client.get('/api/v1/me/following-feed', params={**params, 'scope': 'community', 'cursor': cursor}).status_code == 409
    client.post('/api/v1/auth/login', json={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    assert client.get('/api/v1/me/following-feed', params={**params, 'cursor': cursor}).status_code == 409
    a = {'Authorization': 'Bearer ' + client.auth_a['token']}
    assert client.delete('/api/v1/me/follows/communities/number-theory', headers=a).status_code == 200
    assert client.get('/api/v1/me/following-feed', headers=a).json()['items'] == []
    assert client.get('/api/v1/me/following-feed').json()['items']


def test_web_pagination_scope_and_expired(client):
    page = client.get('/account/following', params={'scope': 'author', 'community': 'number-theory'})
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    href = html.unescape(re.search(r'href="([^"]+)"[^>]*data-following-next', page.text).group(1))
    assert 'scope=author' in href and 'community=number-theory' in href
    assert '动态合成 324' in client.get(href).text
    expired = client.get('/account/following', params={'scope': 'author', 'cursor': 'bad'})
    assert expired.status_code == 409 and '重新查询' in expired.text
    client.post('/logout')
    assert client.get('/api/v1/me/following-feed').status_code == 401
    assert client.get('/account/following', follow_redirects=False).headers['location'].startswith('/login?next=')
