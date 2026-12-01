import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'visibility.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'visibility-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email='qiao.bei@outside.example'):
    result = client.post('/api/v1/auth/login', json={
        'email': email, 'password': 'fixture-password'
    })
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json()['token']}


def hide(client, mode):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if mode == 'community':
            db.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=102)")
        elif mode == 'topic':
            db.execute("UPDATE topics SET visibility='private' WHERE id=102")
        elif mode == 'withdrawn':
            db.execute("UPDATE topics SET state='withdrawn' WHERE id=102")
        db.commit()


@pytest.mark.parametrize('mode', ['community', 'topic', 'withdrawn'])
def test_hidden_topic_is_not_listed_in_public_profile_json_or_html(client, mode):
    title = '紧性假设是否还能省去'
    profile = client.get('/api/v1/users/lin-an')
    page = client.get('/users/lin-an')
    assert title in profile.text and profile.headers['cache-control'] == 'no-store'
    assert title in page.text and page.headers['cache-control'] == 'no-store'
    hide(client, mode)
    assert title not in client.get('/api/v1/users/lin-an').text
    assert title not in client.get('/users/lin-an').text


@pytest.mark.parametrize('mode', ['community', 'topic', 'withdrawn'])
def test_hidden_topic_is_not_listed_in_another_users_feed(client, mode):
    headers = login(client)
    assert any(item['id'] == 102 for item in client.get('/api/v1/me/feed', headers=headers).json()['items'])
    hide(client, mode)
    response = client.get('/api/v1/me/feed', headers=headers)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'private, no-store'
    assert all(item['id'] != 102 for item in response.json()['items'])
    assert '紧性假设是否还能省去' not in response.text


@pytest.mark.parametrize('mode', ['community', 'topic', 'withdrawn', 'floor'])
def test_reply_form_never_exposes_a_hidden_floor_excerpt(client, mode):
    url = '/discussions/102/reply?postNumber=3'
    public_reply = client.get(url)
    assert '这一楼公开讲解' in public_reply.text
    assert public_reply.headers['cache-control'] == 'no-store'
    if mode == 'floor':
        with sqlite3.connect(client.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
            db.commit()
    else:
        hide(client, mode)
    anonymous = client.get(url)
    assert anonymous.status_code == 404
    assert '这一楼公开讲解' not in anonymous.text
    login_result = client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}, follow_redirects=False)
    assert login_result.status_code == 303
    signed_in = client.get(url)
    assert signed_in.status_code == 404
    assert '这一楼公开讲解' not in signed_in.text


@pytest.mark.parametrize('mode', ['community', 'topic', 'withdrawn'])
def test_my_reply_preserves_own_text_but_not_hidden_topic_title(client, mode):
    headers = login(client)
    before = client.get('/api/v1/me/posts', headers=headers).json()['replies']
    reply = next(item for item in before if item['topicId'] == 102 and item['postNumber'] == 2)
    assert reply['topicTitle'] == '紧性假设是否还能省去'
    hide(client, mode)
    after = client.get('/api/v1/me/posts', headers=headers).json()['replies']
    same = next(item for item in after if item['topicId'] == 102 and item['postNumber'] == 2)
    assert same['sourceMarkdown'] == reply['sourceMarkdown']
    assert same['topicTitle'] != '紧性假设是否还能省去'


@pytest.mark.parametrize('mode', ['community', 'topic', 'withdrawn'])
def test_author_topic_does_not_claim_public_when_it_is_hidden(client, mode):
    headers = login(client, 'lin.an@campus.example')
    def topic():
        return next(item for item in client.get('/api/v1/me/posts', headers=headers).json()['topics'] if item['topicId'] == 102)
    assert topic()['publiclyListed'] is True
    hide(client, mode)
    assert topic()['publiclyListed'] is False
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    page = client.get('/account/posts')
    assert '紧性假设是否还能省去，已公开' not in page.text
    assert 'href="/discussions/102"' not in page.text
