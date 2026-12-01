import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'profile.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'profile-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def test_public_contributions_paginate_to_current_public_floors(client):
    old_api = client.get('/api/v1/users/qiao-bei').json()
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        author = conn.execute("SELECT forum_user_id FROM users WHERE handle='qiao-bei'").fetchone()[0]
        for number in range(100, 145):
            state = 'pending' if number == 110 else 'withdrawn' if number == 111 else 'published'
            conn.execute("INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                         "VALUES (102,?,?,?,?,'2026-11-29T00:00:00Z',1)",
                         (number, author, '[replyview]PRIVATE_PROFILE_TEST[/replyview]', state))

    seen = []
    path = '/users/qiao-bei'
    while path:
        response = client.get(path)
        assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
        assert 'PRIVATE_PROFILE_TEST' not in response.text
        numbers = [int(n) for n in re.findall(r'/discussions/102\?postNumber=(\d+)#post-\d+', response.text)]
        assert len(numbers) <= 20
        seen.extend(numbers)
        match = re.search(r'href="(/users/qiao-bei\?after=\d+)">下一页', response.text)
        path = match.group(1) if match else None
    assert set(range(100, 145)) - {110, 111} <= set(seen)
    assert 110 not in seen and 111 not in seen and len(seen) == len(set(seen))
    assert client.get('/api/v1/users/qiao-bei').json() == old_api

    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=144")
    assert 'postNumber=144#post-144' not in client.get('/users/qiao-bei').text
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE topics SET visibility='private' WHERE id=102")
    assert '/discussions/102?' not in client.get('/users/qiao-bei').text


@pytest.mark.parametrize('cursor', ['0', '-1', 'abc', '9223372036854775808', '9' * 100])
def test_invalid_contribution_cursor_is_rejected(client, cursor):
    assert client.get('/users/qiao-bei', params={'after': cursor}).status_code == 422


def test_profile_actions_depend_on_viewer(client):
    guest = client.get('/users/qiao-bei')
    assert '登录后关注用户' in guest.text and '编辑我的资料' not in guest.text
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    own = client.get('/users/qiao-bei')
    assert '编辑我的资料' in own.text and '关注用户' not in own.text
    other = client.get('/users/lin-an')
    assert '关注用户' in other.text and '编辑我的资料' not in other.text
