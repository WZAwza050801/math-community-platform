from contextlib import closing
import hashlib
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'topic-review.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'topic-review-web-isolated-test')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def bearer_login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def web_login(client, email='s1@campus.example'):
    client.cookies.clear()
    response = client.post('/login', data={'email': email, 'password': 'fixture-password'},
                           follow_redirects=False)
    assert response.status_code == 303


def create_pending(client, marker):
    client.cookies.clear()
    author = bearer_login(client, 'lin.an@campus.example')
    response = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory',
        'title': f'P31 {marker}',
        'sourceMarkdown': f'{marker} 的合成待审正文，含 \\(n^2\\)。',
        'topicKind': 'new_question',
        'intentId': 'p31-create-' + hashlib.sha256(marker.encode('utf-8')).hexdigest()[:16],
    })
    assert response.status_code == 200, response.text
    assert response.json()['state'] == 'pending'
    client.cookies.clear()
    return response.json()


def review_fields(page, topic_id):
    match = re.search(
        rf'<form[^>]*action="/staff/topics/{topic_id}/decision"[^>]*>(.*?)</form>',
        page.text, re.S)
    assert match is not None, page.text
    fields = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', match.group(1)))
    assert set(fields) == {'csrf', 'expectedVersion', 'intentId'}
    assert fields['csrf'] and fields['expectedVersion'] == '1' and fields['intentId']
    return fields


def topic_record(client, topic_id):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        conn.row_factory = sqlite3.Row
        topic = conn.execute(
            'SELECT state,version,review_reason FROM topics WHERE id=?', (topic_id,)).fetchone()
        post = conn.execute(
            'SELECT state FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()
    assert topic is not None and post is not None
    return {**dict(topic), 'post_state': post['state']}


def pending_count(client):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM topics WHERE state='pending'").fetchone()[0]


def test_page_permissions_real_count_csrf_and_reason_contract(client):
    created = create_pending(client, '权限与数量')
    topic_id = created['topicId']

    client.cookies.clear()
    assert client.get('/staff/topics').status_code == 403
    member = bearer_login(client, 'qiao.bei@outside.example')
    client.cookies.clear()
    assert client.get('/staff/topics', headers=member).status_code == 403

    web_login(client)
    page = client.get('/staff/topics')
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'private, no-store'
    assert '站务' in page.text and '主题审核' in page.text
    assert '待审主题通过后才出现在公开列表。退回时必须写明理由。' in page.text
    expected_count = pending_count(client)
    assert re.search(rf'class="staff-topic-count"[^>]*>\s*<strong>{expected_count}</strong> 个待审主题', page.text)
    assert 'P31 权限与数量' in page.text and '权限与数量 的合成待审正文' in page.text
    assert '处理说明（退回时必填）' in page.text
    textarea = re.search(r'<textarea name="reason"[^>]*>', page.text).group(0)
    assert 'required' not in textarea and '写明需要修改的地方' in textarea

    fields = review_fields(page, topic_id)
    denied = client.post(f'/staff/topics/{topic_id}/decision', data={
        'expectedVersion': fields['expectedVersion'], 'intentId': fields['intentId'],
        'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert denied.status_code == 403
    assert topic_record(client, topic_id) == {
        'state': 'pending', 'version': 1, 'review_reason': None, 'post_state': 'pending'}


def test_web_approve_allows_empty_reason_and_publishes_opening(client):
    created = create_pending(client, '空说明通过')
    topic_id = created['topicId']
    web_login(client)
    fields = review_fields(client.get('/staff/topics'), topic_id)

    approved = client.post(f'/staff/topics/{topic_id}/decision', data={
        **fields, 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert approved.status_code == 303
    assert approved.headers['location'] == '/staff/topics'
    assert topic_record(client, topic_id) == {
        'state': 'published', 'version': 2, 'review_reason': None, 'post_state': 'published'}
    queue = client.get('/staff/topics')
    assert 'P31 空说明通过' not in queue.text
    remaining = pending_count(client)
    assert re.search(rf'class="staff-topic-count"[^>]*>\s*<strong>{remaining}</strong> 个待审主题', queue.text)


def test_web_return_requires_reason_then_records_revision(client):
    created = create_pending(client, '退回说明')
    topic_id = created['topicId']
    web_login(client)
    fields = review_fields(client.get('/staff/topics'), topic_id)

    missing = client.post(f'/staff/topics/{topic_id}/decision', data={
        **fields, 'action': 'return', 'reason': '  ',
    }, follow_redirects=False)
    assert missing.status_code == 422
    assert missing.headers['cache-control'] == 'private, no-store'
    assert '退回要写理由' in missing.text
    assert 'staff-topic-count' not in missing.text
    assert topic_record(client, topic_id) == {
        'state': 'pending', 'version': 1, 'review_reason': None, 'post_state': 'pending'}

    returned = client.post(f'/staff/topics/{topic_id}/decision', data={
        **fields, 'action': 'return', 'reason': '请补充关键推导。',
    }, follow_redirects=False)
    assert returned.status_code == 303
    assert returned.headers['location'] == '/staff/topics'
    assert topic_record(client, topic_id) == {
        'state': 'needs_revision', 'version': 2,
        'review_reason': '请补充关键推导。', 'post_state': 'pending'}


def test_stale_second_page_cannot_overwrite_first_return(client):
    created = create_pending(client, '双页面旧版本')
    topic_id = created['topicId']
    web_login(client)
    first = review_fields(client.get('/staff/topics'), topic_id)
    second = review_fields(client.get('/staff/topics'), topic_id)
    assert first['intentId'] != second['intentId']

    returned = client.post(f'/staff/topics/{topic_id}/decision', data={
        **first, 'action': 'return', 'reason': '第一次退回保持不变。',
    }, follow_redirects=False)
    assert returned.status_code == 303
    expected = {
        'state': 'needs_revision', 'version': 2,
        'review_reason': '第一次退回保持不变。', 'post_state': 'pending'}
    assert topic_record(client, topic_id) == expected

    stale = client.post(f'/staff/topics/{topic_id}/decision', data={
        **second, 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert stale.status_code == 409
    assert stale.headers['cache-control'] == 'private, no-store'
    assert '这份审核已经有了结果，请刷新。' in stale.text
    assert topic_record(client, topic_id) == expected


def test_revoked_staff_old_form_is_forbidden_and_does_not_change_topic(client):
    created = create_pending(client, '撤权旧表单')
    topic_id = created['topicId']
    web_login(client)
    fields = review_fields(client.get('/staff/topics'), topic_id)
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        conn.execute("UPDATE users SET roles='[]' WHERE email='s1@campus.example'")
        conn.commit()

    revoked = client.post(f'/staff/topics/{topic_id}/decision', data={
        **fields, 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert revoked.status_code == 403
    assert topic_record(client, topic_id) == {
        'state': 'pending', 'version': 1, 'review_reason': None, 'post_state': 'pending'}
