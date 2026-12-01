import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'mentions.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'mention-notifications-test')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def event_rows(client, post_id):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        return db.execute("SELECT user_id,kind FROM notifications WHERE event_key IN (?,?) ORDER BY user_id,kind",
                          (f'reply:{post_id}', f'mention:{post_id}')).fetchall()


def test_public_reply_mentions_are_deduplicated_and_ignore_code_math_and_hidden(client):
    actor = login(client, 'qiao.bei@outside.example')
    source = ('@lin-an [@wei-wei](/users/wei-wei) @wei-wei `@jiang-he` '
              '\\(@ruan-dang\\) [replyview]@shen-er[/replyview] @qiao-bei email@shen-yi')
    payload = {'sourceMarkdown': source, 'intentId': 'mention-public-reply-01'}
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json=payload)
    assert posted.status_code == 200 and posted.json()['state'] == 'published'
    assert client.post('/api/v1/discussions/102/replies', headers=actor, json=payload).json() == posted.json()
    assert event_rows(client, posted.json()['postId']) == [('user-a', 'reply'), ('user-u', 'mention')]


def test_mentions_skip_closed_accounts_and_both_block_directions(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO blocks VALUES ('user-u','user-b')")
        db.execute("INSERT INTO blocks VALUES ('user-b','user-r')")
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-e'")
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': '@wei-wei @ruan-dang @jiang-he', 'intentId': 'mention-blocked-reply-01'})
    assert posted.status_code == 200
    assert event_rows(client, posted.json()['postId']) == [('user-a', 'reply')]


def test_pending_reply_notifies_mention_only_when_staff_approves(client):
    actor = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    posted = client.post('/api/v1/discussions/105/replies', headers=actor, json={
        'sourceMarkdown': '待审 @wei-wei', 'intentId': 'mention-pending-reply-01'})
    post = posted.json()
    assert post['state'] == 'pending' and event_rows(client, post['postId']) == []
    path = f"/api/v1/staff/discussions/105/posts/{post['postNumber']}/approve"
    decision = {'expectedPostVersion': 1, 'intentId': 'mention-approve-reply-01', 'reason': '审核通过'}
    assert client.post(path, headers=staff, json=decision).status_code == 200
    assert client.post(path, headers=staff, json=decision).status_code == 200
    assert ('user-u', 'mention') in event_rows(client, post['postId'])
    assert event_rows(client, post['postId']).count(('user-u', 'mention')) == 1


def test_pending_topic_notifies_mentions_only_after_publication(client):
    actor = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    posted = client.post('/api/v1/discussions', headers=actor, json={
        'communitySlug': 'number-theory', 'title': '提及测试', 'sourceMarkdown': '讨论 @wei-wei',
        'intentId': 'mention-pending-topic-01'})
    assert posted.status_code == 200 and posted.json()['state'] == 'pending'
    topic_id = posted.json()['topicId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post_id = db.execute('SELECT id FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()[0]
    assert event_rows(client, post_id) == []
    decision = {'action': 'approve', 'expectedVersion': 1, 'intentId': 'mention-approve-topic-01'}
    assert client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json=decision).status_code == 200
    assert event_rows(client, post_id) == [('user-u', 'mention')]


def test_mention_notification_failure_rolls_back_publication(client, monkeypatch):
    from site_app import publication_notifications
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0]
    def fail(*args):
        raise RuntimeError('synthetic mention failure')
    monkeypatch.setattr(publication_notifications, 'emit_mention_notifications', fail)
    with pytest.raises(RuntimeError, match='synthetic mention failure'):
        client.post('/api/v1/discussions/102/replies', headers=actor, json={
            'sourceMarkdown': '回滚 @wei-wei', 'intentId': 'mention-rollback-01'})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0] == before


def test_correction_removes_or_hides_mention_without_sending_new_one(client):
    actor = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'wei.wei@campus.example')
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': '公开 @wei-wei', 'intentId': 'mention-before-correction-01'}).json()
    assert ('user-u', 'mention') in event_rows(client, posted['postId'])
    corrected = client.post(f"/api/v1/discussions/102/posts/{posted['postNumber']}/corrections", headers=actor, json={
        'sourceMarkdown': '[replyview]@wei-wei[/replyview] 公开 @jiang-he', 'reason': '更正可见范围',
        'expectedVersion': 1, 'intentId': 'mention-correction-01'})
    assert corrected.status_code == 200 and corrected.json()['state'] == 'published'
    inbox = client.get('/api/v1/me/notifications', headers=reader).json()['items']
    assert not any(item['postNumber'] == posted['postNumber'] for item in inbox)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT kind FROM notifications WHERE user_id='user-u' AND event_key=?",
                          (f"mention:{posted['postId']}",)).fetchone()[0] == 'mention_stale'
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE user_id='user-e' AND event_key=?",
                          (f"mention:{posted['postId']}",)).fetchone()[0] == 0


def test_restricted_attachment_filename_does_not_trigger_public_mention(client):
    actor = login(client, 'qiao.bei@outside.example')
    staged = client.post('/api/v1/me/file-drafts/hidden-mention-file-01?name=%40wei-wei.tex',
                         headers={**actor, 'Content-Type': 'application/octet-stream'}, content=b'proof')
    assert staged.status_code == 200
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': '公开 @jiang-he 文件 @wei-wei.tex [replyview]隐藏正文[/replyview]',
        'attachmentIds': [staged.json()['attachmentId']], 'intentId': 'hidden-file-mention-post-01'})
    assert posted.status_code == 200
    rows = event_rows(client, posted.json()['postId'])
    assert ('user-e', 'mention') in rows
    assert ('user-u', 'mention') not in rows
    assert '@wei-wei.tex' not in client.get('/api/v1/discussions/102').text


def test_approved_restricted_attachment_filename_does_not_trigger_mention(client):
    actor = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    staged = client.post('/api/v1/me/file-drafts/hidden-mention-review-file-01?name=%40wei-wei.tex',
                         headers={**actor, 'Content-Type': 'application/octet-stream'}, content=b'proof')
    assert staged.status_code == 200
    posted = client.post('/api/v1/discussions/105/replies', headers=actor, json={
        'sourceMarkdown': '文件 @wei-wei.tex [replyview]隐藏正文[/replyview]',
        'attachmentIds': [staged.json()['attachmentId']], 'intentId': 'hidden-file-mention-review-01'}).json()
    assert posted['state'] == 'pending' and event_rows(client, posted['postId']) == []
    result = client.post(f"/api/v1/staff/discussions/105/posts/{posted['postNumber']}/approve", headers=staff, json={
        'expectedPostVersion': 1, 'intentId': 'hidden-file-mention-review-decision-01', 'reason': '通过'})
    assert result.status_code == 200
    assert ('user-u', 'mention') not in event_rows(client, posted['postId'])


def test_correction_hides_mention_when_it_only_remains_in_restricted_filename(client):
    actor = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'wei.wei@campus.example')
    staged = client.post('/api/v1/me/file-drafts/hidden-mention-file-02?name=%40wei-wei.tex',
                         headers={**actor, 'Content-Type': 'application/octet-stream'}, content=b'proof')
    assert staged.status_code == 200
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': '公开 @wei-wei', 'attachmentIds': [staged.json()['attachmentId']],
        'intentId': 'hidden-file-mention-post-02'}).json()
    assert ('user-u', 'mention') in event_rows(client, posted['postId'])
    corrected = client.post(f"/api/v1/discussions/102/posts/{posted['postNumber']}/corrections", headers=actor, json={
        'sourceMarkdown': '文件 @wei-wei.tex [replyview]隐藏正文[/replyview]', 'reason': '调整可见范围',
        'expectedVersion': 1, 'intentId': 'hidden-file-mention-correction-02'})
    assert corrected.status_code == 200 and corrected.json()['state'] == 'published'
    assert not any(item['postNumber'] == posted['postNumber'] and item['topicId'] == 102
                   for item in client.get('/api/v1/me/notifications', headers=reader).json()['items'])
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT kind FROM notifications WHERE user_id='user-u' AND event_key=?",
                          (f"mention:{posted['postId']}",)).fetchone()[0] == 'mention_stale'


def test_restricted_mentions_stay_private_through_review_unlock_withdrawal_and_correction(client):
    actor = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'wei.wei@campus.example')
    public_recipient = login(client, 'e@campus.example')
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='user-u'")

    secret = 'NOTICE-PRIVATE-8b72'
    source = f'公开 @jiang-he [replyview]{secret} @wei-wei[/replyview]'
    response = client.post('/api/v1/discussions/105/replies', headers=actor, json={
        'sourceMarkdown': source, 'intentId': 'hidden-notice-review-post-01'})
    assert response.status_code == 200
    post = response.json()
    assert post['state'] == 'pending' and event_rows(client, post['postId']) == []
    assert secret not in client.get('/api/v1/discussions/105', headers=reader).text

    approve = f"/api/v1/staff/discussions/105/posts/{post['postNumber']}/approve"
    decision = {'expectedPostVersion': 1, 'intentId': 'hidden-notice-approve-post-01', 'reason': '审核通过'}
    assert client.post(approve, headers=staff, json=decision).status_code == 200
    assert client.post(approve, headers=staff, json=decision).status_code == 200
    assert ('user-e', 'mention') in event_rows(client, post['postId'])
    assert ('user-u', 'mention') not in event_rows(client, post['postId'])
    assert secret not in client.get('/api/v1/discussions/105', headers=reader).text
    assert secret in client.get('/api/v1/discussions/105', headers=staff).text
    for headers in (reader, public_recipient):
        assert secret not in client.get('/api/v1/me/notifications', headers=headers).text

    reply = client.post('/api/v1/discussions/105/replies', headers=reader, json={
        'sourceMarkdown': '申请公开回复', 'intentId': 'hidden-notice-reader-reply-01'}).json()
    assert reply['state'] == 'pending'
    assert secret not in client.get('/api/v1/discussions/105', headers=reader).text
    path = f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/approve"
    assert client.post(path, headers=staff, json={'expectedPostVersion': 1,
        'intentId': 'hidden-notice-approve-reader-01', 'reason': '审核通过'}).status_code == 200
    assert secret in client.get('/api/v1/discussions/105', headers=reader).text
    assert ('user-u', 'mention') not in event_rows(client, post['postId'])

    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic_version = db.execute('SELECT version FROM topics WHERE id=105').fetchone()[0]
        post_version = db.execute('SELECT version FROM posts WHERE id=?', (reply['postId'],)).fetchone()[0]
    withdraw = f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/actions"
    withdrawn = client.post(withdraw, headers=staff, json={
        'action': 'withdraw', 'reason': '撤回公开回复', 'expectedVersion': topic_version,
        'expectedPostVersion': post_version, 'intentId': 'hidden-notice-withdraw-reader-01'})
    assert withdrawn.status_code == 200
    assert secret not in client.get('/api/v1/discussions/105', headers=reader).text
    assert ('user-u', 'mention') not in event_rows(client, post['postId'])

    with sqlite3.connect(client.app.state.settings.db_path) as db:
        version = db.execute('SELECT version FROM posts WHERE id=?', (post['postId'],)).fetchone()[0]
    corrected = client.post(f"/api/v1/discussions/105/posts/{post['postNumber']}/corrections", headers=actor, json={
        'sourceMarkdown': f'公开 [replyview]{secret} @wei-wei @jiang-he[/replyview]',
        'reason': '调整可见范围', 'expectedVersion': version, 'intentId': 'hidden-notice-correct-post-01'})
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()['state'] == 'pending'
    assert any(item['postNumber'] == post['postNumber'] and item['topicId'] == 105
               for item in client.get('/api/v1/me/notifications', headers=public_recipient).json()['items'])
    review_correction = f"/api/v1/staff/corrections/{corrected.json()['correctionId']}/decision"
    assert client.post(review_correction, headers=staff, json={
        'action': 'approve', 'reason': '更正已核对', 'intentId': 'hidden-notice-correct-review-01'}).status_code == 200
    assert not any(item['postNumber'] == post['postNumber'] and item['topicId'] == 105
                   for item in client.get('/api/v1/me/notifications', headers=public_recipient).json()['items']), corrected.json()
    assert secret not in client.get('/api/v1/me/notifications', headers=public_recipient).text
    assert secret not in client.get('/api/v1/discussions/105', headers=reader).text
    assert secret in client.get('/api/v1/discussions/105', headers=actor).text
    assert ('user-u', 'mention') not in event_rows(client, post['postId'])
