import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'synthetic-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as client:
        yield client


def test_withdrawn_floor_disappears_from_news_and_problem_associations(client):
    news = client.get('/api/v1/news/news-demo-01').json()
    problem = client.get('/api/v1/problems/Q-A').json()
    assert news['discussion']['postNumber'] == 3
    assert any(item['topicId'] == 102 and item['postNumber'] == 3 for item in problem['discussions'])
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state = 'withdrawn' WHERE topic_id = 102 AND post_number = 3")
        conn.commit()
    assert client.get('/api/v1/news/news-demo-01').json()['discussion'] is None
    problem = client.get('/api/v1/problems/Q-A').json()
    assert not any(item['topicId'] == 102 and item['postNumber'] == 3 for item in problem['discussions'])
    assert '进入讨论第 3 楼' not in client.get('/news/news-demo-01').text


def test_editor_cannot_link_a_floor_from_a_private_community(client):
    response = client.post('/api/v1/auth/login', json={
        'email': 'e@campus.example', 'password': 'fixture-password',
    })
    assert response.status_code == 200
    token = response.json()['token']
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE communities SET visibility = 'private' WHERE id = (SELECT community_id FROM topics WHERE id = 102)")
        conn.commit()
    created = client.post('/api/v1/staff/news', headers={'Authorization': f'Bearer {token}'}, json={
        'title': '隔离稿件', 'summary': '合成摘要', 'body': '合成正文', 'slug': 'private-target-test',
        'topicId': 102, 'postNumber': 3,
    })
    assert created.status_code == 422, created.text


def test_removed_problem_is_not_linked_from_news_or_discussion(client):
    assert 'Q-A' in client.get('/api/v1/news/news-demo-01').json()['problemUids']
    assert 'Q-A' in client.get('/api/v1/discussions/102?postNumber=3').json()['problemUids']
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        # The archive projection removes a withdrawn problem but preserves historical link rows.
        conn.execute("DELETE FROM problems WHERE problem_uid = 'Q-A'")
        conn.commit()
    assert 'Q-A' not in client.get('/api/v1/news/news-demo-01').json()['problemUids']
    assert 'Q-A' not in client.get('/api/v1/discussions/102?postNumber=3').json()['problemUids']
    assert 'href="/problems/Q-A"' not in client.get('/news/news-demo-01').text
