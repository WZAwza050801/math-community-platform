import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'guard.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'discussion-guard-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND author_id='user-b'")
            db.execute("UPDATE posts SET source_markdown='公开 [replyview]GUARD-SECRET[/replyview]' WHERE topic_id=102 AND post_number=3")
            db.execute("INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version) VALUES (102,200,'user-b','测试回复','published','2026-11-28',1)")
        yield instance


def bearer(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + result.json()['token']}


def check(client, headers):
    response = client.get('/discussions/102', headers={**headers, 'X-Discussion-View-Check': '1'})
    assert response.status_code == 200
    assert 'no-store' in response.headers['cache-control']
    assert 'GUARD-SECRET' not in response.text
    return response.json()


def test_check_tracks_authorized_projection_and_unlock_withdrawal(client):
    reader = bearer(client, 'qiao.bei@outside.example')
    page = client.get('/discussions/102', headers=reader)
    assert 'GUARD-SECRET' in page.text
    signature = re.search(r'data-discussion-guard="([0-9a-f]{64})"', page.text).group(1)
    assert check(client, reader)['signature'] == signature
    assert check(client, reader)['signature'] == signature
    assert check(client, {})['signature'] != signature
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=200")
    assert check(client, reader)['signature'] != signature
    assert 'GUARD-SECRET' not in client.get('/discussions/102', headers=reader).text


def test_check_tracks_quote_target_and_keeps_regular_page_contract(client):
    author = bearer(client, 'lin.an@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET source_markdown=':floor[102:3:1]:' WHERE topic_id=102 AND post_number=200")
    before = check(client, author)['signature']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET source_markdown='修改后的原楼', version=version+1 WHERE topic_id=102 AND post_number=3")
    assert check(client, author)['signature'] != before
    page = client.get('/discussions/102', headers=author)
    assert page.headers['content-type'].startswith('text/html')
    assert 'data-discussion-projection' in page.text


def test_filtered_window_guards_inline_quote_without_restricted_source_in_window(client):
    reader = bearer(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET source_markdown='[replyview]GUARD-SECRET[/replyview] public' WHERE topic_id=102 AND post_number=3")
        db.execute("UPDATE posts SET source_markdown=':floor[102:3:1]:' WHERE topic_id=102 AND post_number=200")
    url = '/discussions/102?window=1&author=qiao-bei'
    page = client.get(url, headers=reader)
    assert 'id="post-3"' not in page.text and 'GUARD-SECRET' in page.text
    signature = re.search(r'data-discussion-guard="([0-9a-f]{64})"', page.text).group(1)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET source_markdown='不同的原楼', version=version+1 WHERE topic_id=102 AND post_number=3")
    result = client.get(url, headers={**reader, 'X-Discussion-View-Check': '1'})
    assert result.json()['signature'] != signature
    assert 'GUARD-SECRET' not in result.text


def test_locked_reader_receives_no_restricted_attachment_or_digest_content(client):
    reader = bearer(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='pending' WHERE topic_id=102 AND post_number=200")
    payload = client.get('/api/v1/discussions/102', headers=reader).json()
    floor = next(post for post in payload['posts'] if post['postNumber'] == 3)
    assert not floor['attachments'] and 'GUARD-SECRET' not in str(floor)
    assert client.get('/api/v1/attachments/demo-pdf-1/content', headers=reader).status_code == 404
    assert 'GUARD-SECRET' not in str(check(client, reader))
