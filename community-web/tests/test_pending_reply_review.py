import sqlite3
import re

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'review.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'pending-reply-review-test')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def submit_pending(client, author, quote=False, attachment_ids=None):
    payload = {'sourceMarkdown': '合成待审回复', 'intentId': 'review-pending-post-01'}
    if quote:
        payload['quoteRef'] = {'topicId': 105, 'postNumber': 1}
    if attachment_ids:
        payload['attachmentIds'] = attachment_ids
    response = client.post('/api/v1/discussions/105/replies', json=payload, headers=author)
    assert response.status_code == 200 and response.json()['state'] == 'pending'
    return response.json()


def test_staff_approval_publishes_once_and_unlocks_in_same_transaction(client):
    reader = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET source_markdown='公开 [replyview]review-secret-123[/replyview]' WHERE topic_id=105 AND post_number=1")
    pending = submit_pending(client, reader)
    endpoint = f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve"
    decision = {'expectedPostVersion': pending['version'], 'intentId': 'approve-pending-reply-01', 'reason': '内容可公开'}
    assert 'review-secret-123' not in client.get('/api/v1/discussions/105', headers=reader).text
    assert client.post(endpoint, json=decision, headers=reader).status_code == 403
    approved = client.post(endpoint, json=decision, headers=staff)
    assert approved.status_code == 200, approved.text
    assert approved.json()['state'] == 'published'
    assert client.post(endpoint, json=decision, headers=staff).json() == approved.json()
    assert client.post(endpoint, json={**decision, 'intentId': 'approve-other-intent-01'}, headers=staff).status_code == 409
    assert 'review-secret-123' in client.get('/api/v1/discussions/105', headers=reader).text
    assert '合成待审回复' in client.get('/discussions/105').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM reply_review_actions WHERE topic_id=105 AND post_number=?', (pending['postNumber'],)).fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE kind='reply' AND topic_id=105 AND post_number=?", (pending['postNumber'],)).fetchone()[0] == 1


def test_review_queue_and_pending_attachment_are_staff_only(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    upload = client.post('/api/v1/me/file-drafts/review-file-upload-01?name=proof.tex',
                         headers={**author, 'Content-Type': 'application/octet-stream'}, content=b'proof')
    assert upload.status_code == 200
    attachment = upload.json()['attachmentId']
    pending = submit_pending(client, author, attachment_ids=[attachment])
    assert client.get('/staff/replies').status_code in (401, 403)
    assert client.get('/staff/replies', headers=author).status_code == 403
    queue = client.get('/staff/replies', headers=staff)
    assert queue.status_code == 200 and '合成待审回复' in queue.text and 'proof.tex' in queue.text
    assert queue.headers['cache-control'] == 'private, no-store'
    path = f"/staff/replies/105/{pending['postNumber']}/attachments/{attachment}"
    own_path = f"/account/replies/105/{pending['postNumber']}/attachments/{attachment}"
    assert client.get(path, headers=author).status_code == 403
    assert client.get(path, headers=staff).content == b'proof'
    assert client.get(own_path, headers=author).content == b'proof'
    assert client.get(own_path, headers=staff).status_code == 404
    assert client.get(f'/api/v1/attachments/{attachment}/content').status_code == 404
    result = client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve", headers=staff,
                         json={'expectedPostVersion': 1, 'intentId': 'approve-file-reply-01', 'reason': '核对附件'})
    assert result.status_code == 200
    assert client.get(path, headers=staff).status_code == 404
    assert client.get(own_path, headers=author).status_code == 404
    assert client.get(f'/api/v1/attachments/{attachment}/content').content == b'proof'


def test_web_review_requires_csrf_and_approves_from_queue(client):
    author = login(client, 'qiao.bei@outside.example')
    pending = submit_pending(client, author)
    assert client.post('/login', data={'email': 's1@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    queue = client.get('/staff/replies')
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    action = f"/staff/replies/105/{pending['postNumber']}/approve"
    data = {'expectedPostVersion': 1, 'intentId': 'web-review-csrf-01', 'reason': '核对正文'}
    assert client.post(action, data=data).status_code == 403
    assert client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve", json=data).status_code == 403
    approved = client.post(action, data={**data, 'csrf': csrf}, follow_redirects=False)
    assert approved.status_code == 303 and approved.headers['location'] == '/staff/replies'


def test_approval_rolls_back_if_notification_creation_fails(client, monkeypatch):
    from site_app import publication_notifications

    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    def fail(*args):
        raise RuntimeError('synthetic notification failure')
    monkeypatch.setattr(publication_notifications, 'emit_reply_notifications', fail)
    with pytest.raises(RuntimeError, match='synthetic notification failure'):
        client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve", headers=staff,
                    json={'expectedPostVersion': 1, 'intentId': 'approve-rollback-01', 'reason': '核对正文'})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state FROM posts WHERE id=?', (pending['postId'],)).fetchone()[0] == 'pending'
        assert db.execute('SELECT COUNT(*) FROM reply_review_actions WHERE post_id=?', (pending['postId'],)).fetchone()[0] == 0


def test_incompatible_review_table_preserves_existing_data(tmp_path):
    from site_app.db import SCHEMA, connect, init_db

    path = tmp_path / 'review-schema-conflict.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.execute('CREATE TABLE reply_review_actions (id INTEGER PRIMARY KEY, note TEXT)')
        db.execute("INSERT INTO reply_review_actions(note) VALUES ('keep')")
        db.commit()
    with pytest.raises(RuntimeError, match='回复审核记录表'):
        init_db(path)
    with connect(path) as db:
        assert db.execute('SELECT note FROM reply_review_actions').fetchone()['note'] == 'keep'


def test_pending_attachment_becomes_unavailable_if_parent_is_hidden(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    upload = client.post('/api/v1/me/file-drafts/review-hidden-file-01?name=proof.tex',
                         headers={**author, 'Content-Type': 'application/octet-stream'}, content=b'proof')
    attachment = upload.json()['attachmentId']
    pending = submit_pending(client, author, attachment_ids=[attachment])
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=105")
    own = f"/account/replies/105/{pending['postNumber']}/attachments/{attachment}"
    review = f"/staff/replies/105/{pending['postNumber']}/attachments/{attachment}"
    assert client.get(own, headers=author).status_code == 404
    assert client.get(review, headers=staff).status_code == 404
    assert '合成待审回复' not in client.get('/staff/replies', headers=staff).text


@pytest.mark.parametrize(('change', 'expected'), [('locked', 409), ('hidden', 404), ('closed', 409), ('quote_changed', 409)])
def test_approval_rechecks_current_state_and_never_publishes_stale_content(client, change, expected):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author, quote=(change == 'quote_changed'))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if change == 'locked':
            db.execute("UPDATE topics SET reply_locked_at='2026-11-29' WHERE id=105")
        elif change == 'hidden':
            db.execute("UPDATE topics SET visibility='private' WHERE id=105")
        elif change == 'closed':
            db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-b'")
        else:
            db.execute("UPDATE posts SET source_markdown='new source',version=version+1 WHERE topic_id=105 AND post_number=1")
    endpoint = f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve"
    result = client.post(endpoint, headers=staff, json={
        'expectedPostVersion': pending['version'], 'intentId': 'review-stale-' + change, 'reason': '检查内容'})
    assert result.status_code == expected, result.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state FROM posts WHERE id=?', (pending['postId'],)).fetchone()[0] == 'pending'
