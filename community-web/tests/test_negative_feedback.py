import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from site_app.db import init_db
from site_app.main import create_app
from site_app.read_api import _post_payload


API = '/api/v1/discussions/102/posts/3/negative-feedback'
MINE = '/api/v1/me/discussions/102/negative-feedback'
FORM = '/discussions/102/posts/3/negative-feedback'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'negative-feedback.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-negative-feedback-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email='lin.an@campus.example', *, web=False):
    credentials = {'email': email, 'password': 'fixture-password'}
    if web:
        assert client.post('/login', data=credentials, follow_redirects=False).status_code == 303
        return re.search(r'name="negativeFeedbackCsrf" value="([^"]+)"',
                         client.get('/discussions/102').text).group(1)
    response = client.post('/api/v1/auth/login', json=credentials)
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def post_payload(client, headers=None, *, window=False):
    endpoint = '/api/v1/discussions/102/post-window?postNumber=3' if window else '/api/v1/discussions/102'
    response = client.get(endpoint, headers=headers)
    assert response.status_code == 200
    return next(post for post in response.json()['posts'] if post['postNumber'] == 3)


def floor_html(response):
    assert response.status_code == 200
    return response.text.split('id="post-3"', 1)[1].split('</section>', 1)[0]


def test_idempotent_feedback_is_independent_per_account_and_nonpunitive(client):
    a = login(client)
    b = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = {table: db.execute(f'SELECT * FROM {table}').fetchall()
                  for table in ('likes', 'reports', 'decisions', 'ledger', 'notifications', 'topics', 'posts')}
    for actor, count in ((a, 1), (a, 1), (b, 2)):
        response = client.post(API, headers=actor, json={'desired': True})
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'private, no-store'
        assert response.json() == {'negativeFeedbackByViewer': True, 'negativeFeedbackCount': count}
    for _ in range(2):
        assert client.post(API, headers=a, json={'desired': False}).json() == {
            'negativeFeedbackByViewer': False, 'negativeFeedbackCount': 1}
    assert client.get(MINE, headers=a).json()['negativeFeedbackPostNumbers'] == []
    assert client.get(MINE, headers=b).json()['negativeFeedbackPostNumbers'] == [3]
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        for table, rows in before.items():
            assert db.execute(f'SELECT * FROM {table}').fetchall() == rows


@pytest.mark.parametrize('payload', [{}, {'desired': None}, {'desired': 0}, {'desired': 1},
                                     {'desired': 'false'}, {'desired': 'true'}, {'desired': []}, {'desired': {}}])
def test_api_requires_explicit_strict_boolean(client, payload):
    actor = login(client)
    response = client.post(API, headers=actor, json=payload)
    assert response.status_code == 422
    assert response.headers['cache-control'] == 'private, no-store'
    assert post_payload(client)['negativeFeedbackCount'] == 0


def test_authentication_verification_and_private_queries(client):
    for response in (client.post(API, json={'desired': True}), client.get(MINE)):
        assert response.status_code == 401
        assert response.headers['cache-control'] == 'private, no-store'
    unverified = login(client, 'wei.wei@campus.example')
    assert client.post(API, headers=unverified, json={'desired': True}).status_code == 403
    actor = login(client)
    assert client.post(API, headers=actor, json={'desired': True}).status_code == 200
    mine = client.get(MINE, headers=actor)
    assert mine.json() == {'topicId': 102, 'negativeFeedbackPostNumbers': [3]}
    assert mine.headers['cache-control'] == 'private, no-store'
    other = login(client, 'qiao.bei@outside.example')
    assert client.get(MINE, headers=other).json()['negativeFeedbackPostNumbers'] == []
    for window in (False, True):
        public = post_payload(client, window=window)
        assert public['negativeFeedbackCount'] == 1
        assert 'negativeFeedbackByViewer' not in public
        assert post_payload(client, actor, window=window)['negativeFeedbackByViewer'] is True
        assert post_payload(client, other, window=window)['negativeFeedbackByViewer'] is False


@pytest.mark.parametrize('update,topic_hidden', [
    ("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=102)", True),
    ("UPDATE topics SET visibility='private' WHERE id=102", True),
    ("UPDATE topics SET state='withdrawn' WHERE id=102", True),
    ("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3", False),
])
def test_withdrawn_or_private_targets_do_not_leak_feedback(client, update, topic_hidden):
    actor = login(client)
    assert client.post(API, headers=actor, json={'desired': True}).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute(update)
    for desired in (True, False):
        response = client.post(API, headers=actor, json={'desired': desired})
        assert response.status_code == 404
        assert response.headers['cache-control'] == 'private, no-store'
        assert 'negativeFeedback' not in response.text
    mine = client.get(MINE, headers=actor)
    assert mine.headers['cache-control'] == 'private, no-store'
    if topic_hidden:
        assert mine.status_code == 404 and 'negativeFeedback' not in mine.text
    else:
        assert mine.json()['negativeFeedbackPostNumbers'] == []
    for endpoint in ('/api/v1/discussions/102', '/api/v1/discussions/102/post-window?postNumber=3'):
        response = client.get(endpoint, headers=actor)
        if topic_hidden:
            assert response.status_code == 404 and 'negativeFeedback' not in response.text
        else:
            assert all(post['postNumber'] != 3 for post in response.json()['posts'])
    # Even a retained floor passed directly to the common payload builder discloses no feedback.
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT p.*,u.handle AS author_handle,u.nickname AS author_nickname,"
                         "0 AS like_count,0 AS correction_count FROM posts p JOIN users u ON u.forum_user_id=p.author_id "
                         "WHERE p.topic_id=102 AND p.post_number=3").fetchone()
        payload = _post_payload(db, row, 'http://testserver', [])
        assert 'negativeFeedbackCount' not in payload and 'negativeFeedbackByViewer' not in payload
        assert db.execute('SELECT COUNT(*) FROM post_negative_feedback').fetchone()[0] == 1


def test_web_and_cookie_api_csrf_original_floor_and_account_switch(client):
    csrf = login(client, web=True)
    for endpoint, kwargs in ((FORM, {'data': {'desired': '1'}}),
                             (API, {'json': {'desired': True}})):
        denied = client.post(endpoint, follow_redirects=False, **kwargs)
        assert denied.status_code == 403
        assert denied.headers['cache-control'] == 'private, no-store'
    assert client.post(API, json={'desired': True}, headers={'X-CSRF-Token': csrf}).status_code == 200
    for path in ('/discussions/102', '/discussions/102?window=1&postNumber=3'):
        page = client.get(path)
        floor = floor_html(page)
        assert '你已提交负反馈' in floor and '负反馈 1' in floor
        assert '不扣分、不触发处罚' in floor
        assert page.headers['cache-control'] == 'private, no-store'
    response = client.post(FORM, data={'desired': '0', 'negativeFeedbackCsrf': csrf}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/discussions/102?postNumber=3#post-3'
    assert response.headers['cache-control'] == 'private, no-store'
    login(client, 'qiao.bei@outside.example', web=True)
    assert client.post(FORM, data={'desired': '1', 'negativeFeedbackCsrf': csrf}, follow_redirects=False).status_code == 403
    assert client.post(API, json={'desired': True}, headers={'X-CSRF-Token': csrf}).status_code == 403
    assert '你尚未提交负反馈' in floor_html(client.get('/discussions/102?postNumber=3'))
    assert client.post(FORM, data={'desired': 'true', 'negativeFeedbackCsrf': csrf}, follow_redirects=False).status_code == 422


def test_old_process_guard_hides_controls_with_new_template(client):
    login(client, web=True)
    assert 'data-negative-feedback' in client.get('/discussions/102').text
    del client.app.state.negative_feedback_enabled
    page = client.get('/discussions/102')
    assert page.status_code == 200
    assert 'data-negative-feedback' not in page.text
    assert 'name="negativeFeedbackCsrf"' not in page.text


def test_unavailable_and_oversized_targets_fail_closed(client):
    actor = login(client)
    for endpoint, method, kwargs in ((API, 'post', {'json': {'desired': True}}), (MINE, 'get', {})):
        response = getattr(client, method)(endpoint, headers={**actor, 'x-demo-forum': 'down'}, **kwargs)
        assert response.status_code == 503
        assert response.headers['cache-control'] == 'private, no-store'
        assert 'negativeFeedback' not in response.text
    for path in ('/api/v1/discussions/999999999999999999999/posts/3/negative-feedback',
                 '/api/v1/discussions/102/posts/999999999999999999999/negative-feedback'):
        assert client.post(path, headers=actor, json={'desired': True}).status_code == 404
    assert client.get('/api/v1/me/discussions/999999999999999999999/negative-feedback', headers=actor).status_code == 404


def test_schema_upgrade_preserves_existing_rows_and_feedback(client):
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        before = db.execute('SELECT id,source_markdown FROM posts ORDER BY id').fetchall()
        db.execute('DROP TABLE post_negative_feedback')
    init_db(path)
    actor = login(client)
    assert client.post(API, headers=actor, json={'desired': True}).status_code == 200
    init_db(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id,source_markdown FROM posts ORDER BY id').fetchall() == before
        assert db.execute('SELECT COUNT(*) FROM post_negative_feedback').fetchone()[0] == 1
        db.execute('PRAGMA foreign_keys=ON')
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO post_negative_feedback VALUES ('user-a',102,999999,'2026-12-02T00:00:00Z')")


def test_missing_payload_fields_hide_feedback_controls(client, monkeypatch):
    login(client, web=True)
    monkeypatch.setattr('site_app.read_api._negative_feedback_payload', lambda *args: {})
    for path in ('/discussions/102', '/discussions/102?window=1&postNumber=3'):
        page = client.get(path)
        assert page.status_code == 200
        assert 'data-negative-feedback' not in page.text


def test_account_closure_removes_only_own_feedback(client):
    a = login(client)
    b = login(client, 'qiao.bei@outside.example')
    for actor in (a, b):
        assert client.post(API, headers=actor, json={'desired': True}).status_code == 200
    response = client.post('/account/closure', headers=a, data={
        'email': 'lin.an@campus.example', 'password': 'fixture-password',
        'confirmation': '注销社区账号', 'intentId': 'negative-feedback-closure-001',
    }, follow_redirects=False)
    assert response.status_code == 303
    assert client.get(MINE, headers=a).status_code == 401
    assert client.get(MINE, headers=b).json()['negativeFeedbackPostNumbers'] == [3]
    assert post_payload(client)['negativeFeedbackCount'] == 1


def test_concurrent_repeated_desired_creates_one_record(client):
    actor = login(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(API, headers=actor, json={'desired': True}), range(2)))
    assert all(response.status_code == 200 and response.json()['negativeFeedbackCount'] == 1 for response in results)
    assert post_payload(client)['negativeFeedbackCount'] == 1
