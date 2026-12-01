import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'review-target.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'review-target-isolated-secret')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND post_number=3")
            db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
        yield instance


def login_api(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def notification_section(page, body):
    return re.search(r'<section>\s*<p>' + re.escape(body) + r'.*?</section>', page, re.S).group()


def test_actual_correction_review_links_to_corrections_and_marks_read(client):
    author = login_api(client, 'lin.an@campus.example')
    staff = login_api(client, 's1@campus.example')
    pending = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json={
        'sourceMarkdown': '更正后正文', 'reason': '补充理由', 'expectedVersion': 1,
        'intentId': 'review-target-correction-01',
    })
    assert pending.status_code == 200 and pending.json()['state'] == 'pending'
    correction_id = pending.json()['correctionId']
    decision = client.post(f'/api/v1/staff/corrections/{correction_id}/decision', headers=staff, json={
        'action': 'return', 'reason': '请补充条件', 'intentId': 'review-target-decision-01',
    })
    assert decision.status_code == 200
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    page = client.get('/account/notifications?kind=review&unread=1')
    section = notification_section(page.text, '楼层更正审核有了结果。')
    assert 'href="/account/corrections"' in section and '查看我的楼层更正' in section
    csrf = re.search(r'name="csrf" value="([^"]+)"', section).group(1)
    path = re.search(r'action="([^"]+/read)"', section).group(1)
    assert client.post(path, follow_redirects=False).status_code == 403
    read = client.post(path, data={'csrf': csrf}, follow_redirects=False)
    assert read.status_code == 303 and read.headers['location'] == '/account/corrections'
    assert client.post(path, data={'csrf': csrf}, follow_redirects=False).headers['location'] == '/account/corrections'
    assert '请补充条件' in client.get('/account/corrections').text
    assert '楼层更正审核有了结果。' not in client.get('/account/notifications?kind=review&unread=1').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT event_key FROM notifications WHERE user_id='user-a' AND body=?",
                          ('楼层更正审核有了结果。',)).fetchone()[0] == f'review:correction:{correction_id}'


def test_legacy_correction_and_unrelated_reviews_keep_distinct_targets(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.executemany('INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind,event_key) VALUES (?,?,?,?,?,?,?,?)', [
            ('legacy-correction', 'user-a', '楼层更正审核有了结果。', 102, 3, '2026-11-28T08:00:00Z', 'review', None),
            ('topic-review', 'user-a', '主题审核有了结果。', 102, 1, '2026-11-28T08:00:01Z', 'review', None),
            ('other-owner', 'user-b', '楼层更正审核有了结果。', 102, 3, '2026-11-28T08:00:02Z', 'review', None),
            ('modern-correction', 'user-a', '更新后的更正通知', 102, 3, '2026-11-28T08:00:03Z', 'review', 'review:correction:42'),
            ('other-key', 'user-a', '楼层更正审核有了结果。', 102, 3, '2026-11-28T08:00:04Z', 'review', 'review:topic:999'),
        ])
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    page = client.get('/account/notifications?kind=review')
    sections = re.findall(r'<section>.*?</section>', page.text, re.S)
    legacy = next(section for section in sections if '/legacy-correction/read' in section)
    other_key = next(section for section in sections if '/other-key/read' in section)
    modern = notification_section(page.text, '更新后的更正通知')
    topic = notification_section(page.text, '主题审核有了结果。')
    assert 'href="/account/corrections"' in legacy
    assert 'href="/account/corrections"' in modern
    assert 'href="/account/posts"' in other_key
    assert 'href="/account/posts"' in topic
    csrf = re.search(r'name="csrf" value="([^"]+)"', legacy).group(1)
    assert client.post('/account/notifications/legacy-correction/read', data={'csrf': csrf}, follow_redirects=False).headers['location'] == '/account/corrections'
    assert client.post('/account/notifications/topic-review/read', data={'csrf': csrf}, follow_redirects=False).headers['location'] == '/account/posts'
    assert client.post('/account/notifications/other-owner/read', data={'csrf': csrf}, follow_redirects=False).status_code == 404


def test_optional_read_target_keeps_default_contract_and_owner_isolation(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.executemany('INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind,event_key) VALUES (?,?,?,?,?,?,?,?)', [
            ('new-correction', 'user-a', '新文案', 102, 3, '2026-11-28T08:00:00Z', 'review', 'review:correction:42'),
            ('old-correction', 'user-a', '楼层更正审核有了结果。', 102, 3, '2026-11-28T08:00:01Z', 'review', None),
            ('topic-review', 'user-a', '主题审核有了结果。', 102, 1, '2026-11-28T08:00:02Z', 'review', None),
            ('ordinary-reply', 'user-a', '有人回复了你。', 102, 3, '2026-11-28T08:00:03Z', 'reply', None),
            ('legacy-reply-review', 'user-a', '你的回复已通过审核。', 102, 3, '2026-11-28T08:00:04Z', 'review', None),
            ('modern-reply-review', 'user-a', '更新后的审核文案', 102, 3, '2026-11-28T08:00:05Z', 'review', 'review:reply:42'),
            ('other-review-key', 'user-a', '你的回复已通过审核。', 102, 3, '2026-11-28T08:00:06Z', 'review', 'review:topic:42'),
        ])
    author = login_api(client, 'lin.an@campus.example')
    other = login_api(client, 'qiao.bei@outside.example')
    path = '/api/v1/me/notifications/new-correction/read'
    assert client.post(path + '?includeTargetType=true', headers=other).status_code == 404
    ordinary = client.post(path, headers=author)
    assert ordinary.json() == {'id': 'new-correction', 'read': True}
    optional = client.post(path + '?includeTargetType=true', headers=author)
    assert optional.json() == {'id': 'new-correction', 'read': True, 'targetType': 'correction_review'}
    assert client.post('/api/v1/me/notifications/old-correction/read?includeTargetType=true', headers=author).json()['targetType'] == 'correction_review'
    assert client.post('/api/v1/me/notifications/topic-review/read?includeTargetType=true', headers=author).json()['targetType'] == 'submission_review'
    assert client.post('/api/v1/me/notifications/ordinary-reply/read?includeTargetType=true', headers=author).json()['targetType'] == 'other'
    assert client.post('/api/v1/me/notifications/legacy-reply-review/read?includeTargetType=true', headers=author).json()['targetType'] == 'reply_review'
    assert client.post('/api/v1/me/notifications/modern-reply-review/read?includeTargetType=true', headers=author).json()['targetType'] == 'reply_review'
    assert client.post('/api/v1/me/notifications/other-review-key/read?includeTargetType=true', headers=author).json()['targetType'] == 'submission_review'


def test_optional_read_target_keeps_cookie_csrf_requirement(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) VALUES "
                   "('cookie-correction','user-a','楼层更正审核有了结果。',102,3,'2026-11-28T08:00:00Z','review')")
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    token = re.search(r'name="csrf" value="([^"]+)"', client.get('/account/notifications').text).group(1)
    path = '/api/v1/me/notifications/cookie-correction/read?includeTargetType=true'
    assert client.post(path).status_code == 403
    assert client.post(path, headers={'X-CSRF-Token': token}).json()['targetType'] == 'correction_review'


def test_returned_topic_notification_opens_author_submission_record(client):
    author = login_api(client, 'lin.an@campus.example')
    staff = login_api(client, 's1@campus.example')
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '退回通知测试', 'sourceMarkdown': '合成草稿',
        'intentId': 'notice-topic-create-01',
    })
    assert created.status_code == 200
    topic_id = created.json()['topicId']
    decision = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'return', 'reason': '请补充具体假设', 'expectedVersion': 1,
        'intentId': 'notice-topic-return-01',
    })
    assert decision.status_code == 200
    notifications = client.get('/api/v1/me/notifications', headers=author).json()['items']
    notice = next(item for item in notifications if item['topicId'] == topic_id)
    receipt = client.post(f"/api/v1/me/notifications/{notice['id']}/read?includeTargetType=true", headers=author)
    assert receipt.json()['targetType'] == 'submission_review'
    posts = client.get('/api/v1/me/posts', headers=author).json()['topics']
    returned = next(item for item in posts if item['topicId'] == topic_id)
    assert returned['state'] == 'needs_revision'
    assert returned['reviewReason'] == '请补充具体假设'


def test_actual_reply_approval_notification_targets_own_replies(client):
    author = login_api(client, 'qiao.bei@outside.example')
    staff = login_api(client, 's1@campus.example')
    posted = client.post('/api/v1/discussions/105/replies', headers=author, json={
        'sourceMarkdown': '合成审核通过的回复', 'intentId': 'reply-notice-create-01',
    })
    assert posted.status_code == 200 and posted.json()['state'] == 'pending'
    reply = posted.json()
    approved = client.post(f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/approve", headers=staff, json={
        'expectedPostVersion': reply['version'], 'reason': '检查通过', 'intentId': 'reply-notice-approve-01',
    })
    assert approved.status_code == 200
    notices = client.get('/api/v1/me/notifications', headers=author).json()['items']
    notice = next(item for item in notices if item['body'] == '你的回复已通过审核。')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        event_key = db.execute('SELECT event_key FROM notifications WHERE id=?', (notice['id'],)).fetchone()[0]
        assert event_key == f"review:reply:{reply['postId']}"
    receipt = client.post(f"/api/v1/me/notifications/{notice['id']}/read?includeTargetType=true", headers=author)
    assert receipt.json()['targetType'] == 'reply_review'
    records = client.get('/api/v1/me/posts', headers=author).json()['replies']
    assert any(item['topicId'] == 105 and item['postNumber'] == reply['postNumber'] and item['state'] == 'published' for item in records)
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    page = client.get('/account/notifications?kind=review')
    section = notification_section(page.text, '你的回复已通过审核。')
    assert 'href="/account/posts#my-replies"' in section
    assert '查看我的回复' in section
    assert 'id="my-replies"' in client.get('/account/posts').text


def test_reply_review_html_mark_read_opens_reply_section(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) VALUES "
                   "('legacy-reply-for-web','user-a','你的回复已通过审核。',102,3,'2026-11-28T08:00:00Z','review')")
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    section = notification_section(client.get('/account/notifications?kind=review').text, '你的回复已通过审核。')
    csrf = re.search(r'name="csrf" value="([^"]+)"', section).group(1)
    result = client.post('/account/notifications/legacy-reply-for-web/read', data={'csrf': csrf}, follow_redirects=False)
    assert result.status_code == 303 and result.headers['location'] == '/account/posts#my-replies'
