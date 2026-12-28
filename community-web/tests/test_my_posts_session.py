import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'posts-session.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'posts-session-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def token(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_my_posts_renders_owner_guard_and_only_owner_receives_pending_content(client):
    author = token(client, 'lin.an@campus.example')
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': 'PRIVATE-SUBMISSION-TITLE',
        'sourceMarkdown': 'PRIVATE-SUBMISSION-BODY', 'intentId': 'posts-session-topic-01',
    }).json()
    staff = token(client, 's1@campus.example')
    returned = client.post(f"/api/v1/staff/topics/{created['topicId']}/decision", headers=staff, json={
        'action': 'return', 'reason': 'PRIVATE-REVIEW-REASON', 'expectedVersion': 1,
        'intentId': 'posts-session-return-01',
    })
    assert returned.status_code == 200
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    page = client.get('/account/posts')
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert '<article class="wrap reading"' in page.text
    assert 'PRIVATE-SUBMISSION-TITLE' in page.text and 'PRIVATE-REVIEW-REASON' in page.text
    assert 'data-private-owner="lin-an"' in page.text
    assert 'data-private-session-status' in page.text and 'data-private-draft-recover' in page.text
    assert 'data-private-draft-field' in page.text
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    other = client.get('/account/posts')
    assert 'PRIVATE-SUBMISSION-TITLE' not in other.text and 'PRIVATE-REVIEW-REASON' not in other.text
    client.post('/logout')
    assert client.get('/account/posts', follow_redirects=False).status_code == 303
