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


def return_pending(client, staff, pending, reason='请补充推导细节', intent_id='return-pending-reply-01'):
    endpoint = f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/return"
    response = client.post(endpoint, headers=staff, json={
        'expectedPostVersion': pending['version'], 'intentId': intent_id, 'reason': reason})
    assert response.status_code == 200, response.text
    return response.json()


def test_return_requires_staff_or_bearer(client):
    author = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'lin.an@campus.example')
    pending = submit_pending(client, author)
    endpoint = f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/return"
    decision = {'expectedPostVersion': pending['version'], 'intentId': 'return-staff-only-01', 'reason': '请修改'}
    assert client.post(endpoint, json=decision, headers=author).status_code == 403
    assert client.post(endpoint, json=decision, headers=reader).status_code == 403
    assert client.post('/login', data={'email': 's1@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    assert client.post(endpoint, json=decision).status_code == 403


def test_web_return_requires_csrf_and_redirects_to_queue(client):
    author = login(client, 'qiao.bei@outside.example')
    pending = submit_pending(client, author)
    assert client.post('/login', data={'email': 's1@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    queue = client.get('/staff/replies')
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    action = f"/staff/replies/105/{pending['postNumber']}/return"
    data = {'expectedPostVersion': pending['version'], 'intentId': 'web-return-csrf-01', 'reason': '退回修改'}
    assert client.post(action, data=data).status_code == 403
    returned = client.post(action, data={**data, 'csrf': csrf}, follow_redirects=False)
    assert returned.status_code == 303 and returned.headers['location'] == '/staff/replies'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state FROM posts WHERE id=?', (pending['postId'],)).fetchone()[0] == 'returned'


def test_return_sets_state_reason_and_single_action_row_without_topic_changes(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = db.execute('SELECT reply_count,last_public_activity_at,version FROM topics WHERE id=105').fetchone()
    result = return_pending(client, staff, pending, reason='请补充推导细节')
    assert result['state'] == 'returned' and result['version'] == pending['version'] + 1
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post = db.execute('SELECT state,version FROM posts WHERE id=?', (pending['postId'],)).fetchone()
        assert post[0] == 'returned' and post[1] == pending['version'] + 1
        rows = db.execute('SELECT action,reason,post_version_before,post_version_after FROM reply_review_actions '
                          'WHERE post_id=?', (pending['postId'],)).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == 'return' and rows[0][1] == '请补充推导细节'
        assert rows[0][2] == pending['version'] and rows[0][3] == pending['version'] + 1
        after = db.execute('SELECT reply_count,last_public_activity_at,version FROM topics WHERE id=105').fetchone()
        assert after[0] == before[0] and after[1] == before[1] and after[2] == before[2]
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE user_id='user-b' AND kind='review' "
                          "AND event_key LIKE 'review-reply-return:%'").fetchone()[0] == 1
    assert '合成待审回复' not in client.get('/staff/replies', headers=staff).text
    page = client.get('/account/posts', headers=author)
    assert '已退回' in page.text and '请补充推导细节' in page.text


def test_return_never_emits_public_notifications(client, monkeypatch):
    from site_app import publication_notifications

    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)

    def explode(*args):
        raise RuntimeError('publication notifications must not run on return')
    monkeypatch.setattr(publication_notifications, 'emit_post_publication_notifications', explode)
    result = return_pending(client, staff, pending)
    assert result['state'] == 'returned'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE kind='reply' AND topic_id=105 "
                          'AND post_number=?', (pending['postNumber'],)).fetchone()[0] == 0


def test_return_rolls_back_if_notification_creation_fails(client, monkeypatch):
    from site_app import writes

    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)

    def fail(*args, **kwargs):
        raise RuntimeError('synthetic return notification failure')
    monkeypatch.setattr(writes, '_notify', fail)
    with pytest.raises(RuntimeError, match='synthetic return notification failure'):
        client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/return", headers=staff,
                    json={'expectedPostVersion': pending['version'], 'intentId': 'return-rollback-01',
                          'reason': '退回修改'})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post = db.execute('SELECT state,version FROM posts WHERE id=?', (pending['postId'],)).fetchone()
        assert post[0] == 'pending' and post[1] == pending['version']
        assert db.execute('SELECT COUNT(*) FROM reply_review_actions WHERE post_id=?',
                          (pending['postId'],)).fetchone()[0] == 0


def test_return_rechecks_locked_or_published_or_stale_version(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    endpoint = None

    locked = submit_pending(client, author, quote=False)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET reply_locked_at='2026-11-29' WHERE id=105")
    endpoint = f"/api/v1/staff/discussions/105/posts/{locked['postNumber']}/return"
    result = client.post(endpoint, headers=staff, json={'expectedPostVersion': locked['version'],
                                                        'intentId': 'return-locked-01', 'reason': '退回'})
    assert result.status_code == 409, result.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state FROM posts WHERE id=?', (locked['postId'],)).fetchone()[0] == 'pending'


def test_return_rejects_already_published_reply(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    approved = client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve", headers=staff,
                           json={'expectedPostVersion': pending['version'], 'intentId': 'approve-then-return-01',
                                 'reason': '先公开'})
    assert approved.status_code == 200 and approved.json()['state'] == 'published'
    result = client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/return", headers=staff,
                         json={'expectedPostVersion': approved.json()['version'], 'intentId': 'return-published-01',
                               'reason': '退回'})
    assert result.status_code == 409, result.text


def test_return_rejects_stale_post_version(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET version=version+1 WHERE id=?', (pending['postId'],))
    result = client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/return", headers=staff,
                         json={'expectedPostVersion': pending['version'], 'intentId': 'return-stale-01', 'reason': '退回'})
    assert result.status_code == 409, result.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state FROM posts WHERE id=?', (pending['postId'],)).fetchone()[0] == 'pending'


def test_resubmit_restores_pending_and_approval_reuses_single_review_row(client):
    author = login(client, 'qiao.bei@outside.example')
    other = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    returned = return_pending(client, staff, pending, reason='请补充推导细节')
    endpoint = f"/api/v1/discussions/105/replies/{pending['postNumber']}/revisions"
    payload = {'sourceMarkdown': '修改后的待审回复', 'intentId': 'resubmit-reply-01',
               'expectedPostVersion': returned['version']}
    assert client.post(endpoint, json=payload, headers=other).status_code == 404
    assert client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    assert client.post(endpoint, json=payload).status_code == 403
    result = client.post(endpoint, json=payload, headers=author)
    assert result.status_code == 200, result.text
    assert result.json()['state'] == 'pending' and result.json()['version'] == returned['version'] + 1
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post = db.execute('SELECT state,version,source_markdown FROM posts WHERE id=?', (pending['postId'],)).fetchone()
        assert post[0] == 'pending' and post[1] == returned['version'] + 1
        assert post[2] == '修改后的待审回复'
        assert db.execute('SELECT COUNT(*) FROM reply_review_actions WHERE post_id=?',
                          (pending['postId'],)).fetchone()[0] == 1
    assert '修改后的待审回复' in client.get('/staff/replies', headers=staff).text
    approved = client.post(f"/api/v1/staff/discussions/105/posts/{pending['postNumber']}/approve", headers=staff,
                           json={'expectedPostVersion': result.json()['version'], 'intentId': 'approve-after-resubmit-01',
                                 'reason': '修改后可以公开'})
    assert approved.status_code == 200, approved.text
    assert approved.json()['state'] == 'published'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        row = db.execute('SELECT action,reason,post_version_before,post_version_after FROM reply_review_actions '
                         'WHERE post_id=?', (pending['postId'],)).fetchone()
        assert row[0] == 'approve' and row[1] == '修改后可以公开'
        assert row[2] == returned['version'] + 1 and row[3] == returned['version'] + 2
        assert db.execute('SELECT COUNT(*) FROM reply_review_actions WHERE post_id=?',
                          (pending['postId'],)).fetchone()[0] == 1


def test_returned_and_resubmitted_attachments_stay_downloadable_for_author(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    upload = client.post('/api/v1/me/file-drafts/resubmit-attachment-01?name=proof.tex',
                         headers={**author, 'Content-Type': 'application/octet-stream'}, content=b'proof')
    assert upload.status_code == 200
    attachment = upload.json()['attachmentId']
    pending = submit_pending(client, author, attachment_ids=[attachment])
    return_pending(client, staff, pending, reason='附件需核对')
    own = f"/account/replies/105/{pending['postNumber']}/attachments/{attachment}"
    assert client.get(own, headers=author).content == b'proof'
    resubmitted = client.post(f"/api/v1/discussions/105/replies/{pending['postNumber']}/revisions", headers=author,
                              json={'sourceMarkdown': '修改后带附件重投', 'intentId': 'resubmit-attachment-01',
                                    'expectedPostVersion': pending['version'] + 1})
    assert resubmitted.status_code == 200 and resubmitted.json()['state'] == 'pending'
    assert client.get(own, headers=author).content == b'proof'


def test_resubmit_rejects_stale_version(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    returned = return_pending(client, staff, pending)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET version=version+1 WHERE id=?', (pending['postId'],))
    result = client.post(f"/api/v1/discussions/105/replies/{pending['postNumber']}/revisions", headers=author,
                         json={'sourceMarkdown': '过期重投', 'intentId': 'resubmit-stale-01',
                               'expectedPostVersion': returned['version']})
    assert result.status_code == 409, result.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post = db.execute('SELECT state,source_markdown FROM posts WHERE id=?', (pending['postId'],)).fetchone()
        assert post[0] == 'returned' and post[1] == '合成待审回复'


def test_web_resubmit_requires_write_csrf_and_redirects(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    returned = return_pending(client, staff, pending, reason='重写引言')
    assert client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/account/posts')
    assert '已退回' in page.text and '重写引言' in page.text
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    action = f"/discussions/105/replies/{pending['postNumber']}/revisions"
    data = {'sourceMarkdown': '网页重新提交的正文', 'intentId': 'web-resubmit-01',
            'expectedPostVersion': str(returned['version'])}
    assert client.post(action, data=data).status_code == 403
    done = client.post(action, data={**data, 'writeCsrf': csrf}, follow_redirects=False)
    assert done.status_code == 303
    import urllib.parse
    location = urllib.parse.unquote(done.headers['location'])
    assert '/account/posts' in location and '回复已重新提交' in location
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post = db.execute('SELECT state,source_markdown FROM posts WHERE id=?', (pending['postId'],)).fetchone()
        assert post[0] == 'pending' and post[1] == '网页重新提交的正文'


def test_second_return_after_resubmit_does_not_collide_notification_key(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    returned = return_pending(client, staff, pending, reason='第一轮退回')
    resubmitted = client.post(f"/api/v1/discussions/105/replies/{pending['postNumber']}/revisions", headers=author,
                              json={'sourceMarkdown': '第一轮重投', 'intentId': 'resubmit-round-2-01',
                                    'expectedPostVersion': returned['version']})
    assert resubmitted.status_code == 200, resubmitted.text
    again = return_pending(client, staff, resubmitted.json(), reason='第二轮退回',
                           intent_id='return-pending-reply-round-2-01')
    assert again['state'] == 'returned' and again['version'] == resubmitted.json()['version'] + 1
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        keys = db.execute("SELECT event_key FROM notifications WHERE user_id='user-b' AND kind='review' "
                          "AND event_key LIKE 'review-reply-return:%' ORDER BY event_key").fetchall()
        assert [row[0] for row in keys] == [
            f"review-reply-return:{pending['postId']}:{pending['version'] + 1}",
            f"review-reply-return:{pending['postId']}:{resubmitted.json()['version'] + 1}",
        ]
        assert db.execute('SELECT state FROM posts WHERE id=?', (pending['postId'],)).fetchone()[0] == 'returned'


def test_return_notification_targets_my_replies_and_marks_reply_review(client):
    from site_app.writes import REPLY_RETURN_LEGACY_BODY

    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pending = submit_pending(client, author)
    returned = return_pending(client, staff, pending, reason='通知归类验证')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        row = db.execute("SELECT id FROM notifications WHERE user_id='user-b' AND kind='review' "
                         "AND event_key LIKE 'review-reply-return:%'").fetchone()
        assert row is not None
        notification_id = row[0]
    marked = client.post(f'/api/v1/me/notifications/{notification_id}/read', headers=author,
                         params={'includeTargetType': 'true'})
    assert marked.status_code == 200, marked.text
    assert marked.json()['targetType'] == 'reply_review'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        row = db.execute('SELECT body FROM notifications WHERE id=?', (notification_id,)).fetchone()
        assert row[0] == REPLY_RETURN_LEGACY_BODY
