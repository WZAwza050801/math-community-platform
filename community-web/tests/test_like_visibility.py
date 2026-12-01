import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'likes.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-like-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_like_and_unlike_are_idempotent_and_scoped_to_the_account(client):
    a = login(client, 'lin.an@campus.example')
    b = login(client, 'qiao.bei@outside.example')
    endpoint = '/api/v1/discussions/102/posts/3/like'
    for actor in (a, a, b):
        response = client.post(endpoint, headers=actor, json={'desired': True})
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'private, no-store'
    assert client.post(endpoint, headers=a, json={'desired': False}).json() == {'liked': False, 'likeCount': 1}
    assert client.post(endpoint, headers=a, json={'desired': False}).json() == {'liked': False, 'likeCount': 1}
    assert client.post(endpoint, headers=b, json={'desired': False}).json() == {'liked': False, 'likeCount': 0}
    assert client.post(endpoint, headers=a, json={'desired': 'false'}).status_code == 422
    assert client.get('/api/v1/discussions/102?postNumber=3').json()['posts'][2]['likeCount'] == 0
    too_large = client.post('/api/v1/discussions/999999999999999999999999/posts/3/like', headers=a, json={'desired': True})
    assert too_large.status_code == 404
    assert too_large.headers['cache-control'] == 'private, no-store'


@pytest.mark.parametrize('update', [
    "UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=102)",
    "UPDATE topics SET visibility='private' WHERE id=102",
    "UPDATE topics SET state='withdrawn' WHERE id=102",
    "UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3",
])
def test_like_fails_closed_when_topic_or_floor_is_not_public(client, update):
    actor = login(client, 'lin.an@campus.example')
    endpoint = '/api/v1/discussions/102/posts/3/like'
    assert client.post(endpoint, headers=actor, json={'desired': True}).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute(update)
    for desired in (True, False):
        assert client.post(endpoint, headers=actor, json={'desired': desired}).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM likes WHERE topic_id=102 AND post_number=3').fetchone()[0] == 1


def test_website_like_buttons_require_csrf_and_allow_unlike(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    page = client.get('/discussions/102')
    assert page.headers['cache-control'] == 'private, no-store'
    assert '取消赞同' in page.text
    token = re.search(r'name="likeCsrf" value="([^"]+)"', page.text).group(1)
    endpoint = '/discussions/102/posts/3/like'
    assert client.post(endpoint, data={'desired': '1'}, follow_redirects=False).status_code == 403
    assert client.post(endpoint, data={'desired': '1', 'likeCsrf': token}, follow_redirects=False).status_code == 303
    assert client.post(endpoint, data={'desired': '0', 'likeCsrf': token}, follow_redirects=False).status_code == 303
    assert client.get('/api/v1/discussions/102?postNumber=3').json()['posts'][2]['likeCount'] == 0
    assert client.post('/api/v1/discussions/102/posts/3/like', json={'desired': True}).status_code == 403
    allowed = client.post('/api/v1/discussions/102/posts/3/like', headers={'X-CSRF-Token': token}, json={'desired': True})
    assert allowed.status_code == 200
    assert allowed.headers['cache-control'] == 'private, no-store'


def test_old_web_form_cannot_apply_to_a_new_account(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False)
    token = re.search(r'name="likeCsrf" value="([^"]+)"', client.get('/discussions/102').text).group(1)
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}, follow_redirects=False)
    response = client.post('/discussions/102/posts/3/like', data={'desired': '1', 'likeCsrf': token}, follow_redirects=False)
    assert response.status_code == 403
    assert response.headers['cache-control'] == 'private, no-store'
    assert client.get('/api/v1/discussions/102?postNumber=3').json()['posts'][2]['likeCount'] == 0


def test_private_like_state_is_per_account_no_store_and_public_data_stays_anonymous(client):
    a = login(client, 'lin.an@campus.example')
    b = login(client, 'qiao.bei@outside.example')
    endpoint = '/api/v1/me/discussions/102/likes'
    client.cookies.clear()
    anonymous = client.get(endpoint)
    assert anonymous.status_code == 401
    assert anonymous.headers['cache-control'] == 'private, no-store'
    assert client.post('/api/v1/discussions/102/posts/3/like', headers=a, json={'desired': True}).status_code == 200
    mine = client.get(endpoint, headers=a)
    assert mine.json() == {'topicId': 102, 'likedPostNumbers': [3]}
    assert mine.headers['cache-control'] == 'private, no-store'
    assert client.get(endpoint, headers=b).json() == {'topicId': 102, 'likedPostNumbers': []}
    public = client.get('/api/v1/discussions/102', headers=a)
    assert 'likedByViewer' not in public.text and 'likedPostNumbers' not in public.text
    unavailable = client.get(endpoint, headers={**a, 'x-demo-forum': 'down'})
    assert unavailable.status_code == 503 and unavailable.headers['cache-control'] == 'private, no-store'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    assert client.get(endpoint, headers=a).json() == {'topicId': 102, 'likedPostNumbers': []}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=102")
    hidden = client.get(endpoint, headers=a)
    assert hidden.status_code == 404 and hidden.headers['cache-control'] == 'private, no-store'


def test_website_shows_only_the_current_account_like_state(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False)
    first_page = client.get('/discussions/102')
    assert '你尚未赞同这一楼' in first_page.text
    csrf = re.search(r'name="likeCsrf" value="([^"]+)"', first_page.text).group(1)
    assert client.post('/discussions/102/posts/3/like', data={'desired': '1', 'likeCsrf': csrf}, follow_redirects=False).status_code == 303
    page = client.get('/discussions/102?postNumber=3')
    floor = page.text.split('id="post-3"', 1)[1].split('</section>', 1)[0]
    assert '你已赞同这一楼' in floor
    assert page.headers['cache-control'] == 'private, no-store'
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}, follow_redirects=False)
    page_b = client.get('/discussions/102?postNumber=3')
    floor_b = page_b.text.split('id="post-3"', 1)[1].split('</section>', 1)[0]
    assert '你尚未赞同这一楼' in floor_b and '你已赞同这一楼' not in floor_b
