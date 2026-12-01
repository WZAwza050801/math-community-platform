import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'recent.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'recent-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client, email='qiao.bei@outside.example'):
    assert client.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False).status_code == 303


def test_resolve_returns_only_currently_public_floors_without_source(client):
    payload = {'items': [{'topicId': 102, 'postNumber': 3}, {'topicId': 102, 'postNumber': 3},
                         {'topicId': 102, 'postNumber': 9999}]}
    assert client.post('/api/v1/me/recent-reading/resolve', json=payload).status_code == 401
    login(client)
    response = client.post('/api/v1/me/recent-reading/resolve', json=payload)
    assert response.status_code == 200 and response.headers['cache-control'] == 'private, no-store'
    assert response.json()['handle'] == 'qiao-bei'
    assert response.json()['items'] == [{'topicId': 102, 'postNumber': 3,
                                        'title': '紧性假设是否还能省去',
                                        'href': '/discussions/102?postNumber=3#post-3'}]
    assert 'sourceMarkdown' not in response.text and '这一楼公开讲解' not in response.text
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    assert client.post('/api/v1/me/recent-reading/resolve', json=payload).json()['items'] == []
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=3")
        conn.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    assert client.post('/api/v1/me/recent-reading/resolve', json=payload).json()['items'] == []


@pytest.mark.parametrize('body', [
    {'items': [{'topicId': True, 'postNumber': 3}]},
    {'items': [{'topicId': 102, 'postNumber': -1}]},
    {'items': [{'topicId': 9223372036854775808, 'postNumber': 1}]},
    {'items': [{'topicId': 102, 'postNumber': 1}] * 51},
    {'items': 'bad'},
])
def test_rejects_invalid_or_excessive_record_requests(client, body):
    login(client)
    assert client.post('/api/v1/me/recent-reading/resolve', json=body).status_code == 422


def test_rejects_oversized_or_non_json_body(client):
    login(client)
    assert client.post('/api/v1/me/recent-reading/resolve', content=b'a' * 17000,
                       headers={'Content-Type': 'application/json'}).status_code == 413
    assert client.post('/api/v1/me/recent-reading/resolve', content='{}',
                       headers={'Content-Type': 'text/plain'}).status_code == 415
