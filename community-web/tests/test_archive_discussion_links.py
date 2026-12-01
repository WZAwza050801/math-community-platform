import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.archive.importer import apply_document, rollback
from site_app.db import connect
from site_app.main import create_app
from test_w08_archive import _batch


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'archive-links.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'archive-link-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_editor_links_original_floor_once_without_changing_evidence(client):
    editor = login(client, 'r@campus.example')
    before = client.get('/api/v1/problems/Q-A').json()
    payload = {'topicId': 101, 'postNumber': 1}
    first = client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()['created'] is True
    retry = client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor, json=payload)
    assert retry.status_code == 200 and retry.json()['created'] is False
    after = client.get('/api/v1/problems/Q-A').json()
    assert after['overallStatus'] == before['overallStatus']
    assert after['events'] == before['events']
    assert {(row['topicId'], row['postNumber']) for row in after['discussions']} >= {(101, 1), (102, 3)}
    assert 'Q-A' in client.get('/api/v1/discussions/101').json()['problemUids']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        audit = db.execute("SELECT topic_id, post_number, actor_id FROM archive_editor_topic_links WHERE problem_uid='Q-A'").fetchall()
    assert len(audit) == 1 and audit[0][:2] == (101, 1) and audit[0][2]


def test_existing_link_cannot_be_silently_moved_to_another_floor(client):
    editor = login(client, 'r@campus.example')
    response = client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor,
                           json={'topicId': 102, 'postNumber': 1})
    assert response.status_code == 409
    links = client.get('/api/v1/problems/Q-A').json()['discussions']
    assert any(link['topicId'] == 102 and link['postNumber'] == 3 for link in links)


@pytest.mark.parametrize('payload', [
    {'topicId': True, 'postNumber': 1}, {'topicId': 101, 'postNumber': 0},
    {'topicId': 'not-an-id', 'postNumber': 1}, {'topicId': 101, 'postNumber': 10**30},
])
def test_invalid_target_never_creates_a_link(client, payload):
    editor = login(client, 'r@campus.example')
    assert client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor, json=payload).status_code == 422


def test_permission_and_cookie_csrf(client):
    url = '/api/v1/staff/problems/Q-A/discussion-links'
    body = {'topicId': 101, 'postNumber': 1}
    assert client.post(url, json=body).status_code in (401, 403)
    ordinary = login(client, 'lin.an@campus.example')
    assert client.post(url, headers=ordinary, json=body).status_code == 403
    assert client.post('/login', data={'email': 'r@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    assert client.post(url, json=body).status_code == 403
    assert client.post('/staff/problems/Q-A/discussion-links', data=body).status_code == 403
    page = client.get('/staff/problems/Q-A')
    assert page.headers['cache-control'] == 'private, no-store'
    csrf = re.search(r'name="linkCsrf" value="([^"]+)"', page.text).group(1)
    result = client.post('/staff/problems/Q-A/discussion-links', data={**body, 'linkCsrf': csrf})
    assert result.status_code == 200
    assert '已关联' in result.text


@pytest.mark.parametrize('mode', ['topic', 'community', 'floor'])
def test_hidden_target_cannot_be_added_and_existing_link_disappears(client, mode):
    editor = login(client, 'r@campus.example')
    url = '/api/v1/staff/problems/Q-A/discussion-links'
    payload = {'topicId': 101, 'postNumber': 1}
    assert client.post(url, headers=editor, json=payload).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if mode == 'topic':
            db.execute("UPDATE topics SET visibility='private' WHERE id=101")
        elif mode == 'community':
            db.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=101)")
        else:
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=101 AND post_number=1")
        db.commit()
    assert all(link['topicId'] != 101 for link in client.get('/api/v1/problems/Q-A').json()['discussions'])
    if mode == 'floor':
        assert 'Q-A' not in client.get('/api/v1/discussions/101').json()['problemUids']
    other = client.post('/api/v1/staff/problems/Q-B/discussion-links', headers=editor, json=payload)
    assert other.status_code == 404


def test_batch_switch_and_rollback_keep_editor_link_and_original_floor(client):
    editor = login(client, 'r@campus.example')
    assert client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor,
                       json={'topicId': 101, 'postNumber': 1}).status_code == 200
    with connect(client.app.state.settings.db_path) as db:
        apply_document(db, _batch('links-a', '第一版合成档案'))
        apply_document(db, _batch('links-b', '第二版合成档案'))
        rollback(db, 'links-a')
        assert db.execute("SELECT COUNT(*) FROM archive_editor_topic_links WHERE problem_uid='Q-A' AND topic_id=101").fetchone()[0] == 1
    links = client.get('/api/v1/problems/Q-A').json()['discussions']
    assert {(row['topicId'], row['postNumber']) for row in links} >= {(101, 1), (102, 3)}


def test_audit_failure_rolls_back_the_link(client):
    editor = login(client, 'r@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("CREATE TRIGGER reject_link_audit BEFORE INSERT ON archive_editor_topic_links "
                   "BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END")
        db.commit()
    with pytest.raises(sqlite3.IntegrityError):
        client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor,
                    json={'topicId': 101, 'postNumber': 1})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM topic_problems WHERE problem_uid='Q-A' AND topic_id=101").fetchone()[0] == 0


def test_event_editor_keeps_link_form_after_saving_an_event(client):
    assert client.post('/login', data={'email': 'r@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    response = client.post('/staff/problems/Q-A/events', data={
        'eventType': 'author_claim', 'occurredOn': '2026', 'datePrecision': 'year',
        'scope': 'overall', 'statementRef': 'Q-A', 'sourceTitle': '合成来源',
        'intentId': 'link-form-after-event',
    })
    assert response.status_code == 200
    assert 'name="linkCsrf"' in response.text
    assert '关联公开楼层' in response.text


def test_invalid_event_keeps_link_form_and_editor_input(client):
    assert client.post('/login', data={'email': 'r@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    response = client.post('/staff/problems/Q-A/events', data={
        'eventType': 'author_claim', 'occurredOn': 'invalid', 'datePrecision': 'year',
        'scope': 'overall', 'statementRef': 'Q-A', 'sourceTitle': '保留的合成来源',
        'intentId': 'link-form-after-error',
    })
    assert response.status_code == 422
    assert 'name="linkCsrf"' in response.text
    assert '保留的合成来源' in response.text
