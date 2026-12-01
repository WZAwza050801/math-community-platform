import concurrent.futures
import re
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'notices.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-site-notices-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_notice_draft_publish_expiry_withdraw_and_retry(client):
    staff = login(client, 's1@campus.example')
    user = login(client, 'qiao.bei@outside.example')
    create = {'title': '公告样例', 'body': '公开说明 <script>alert(1)</script>',
              'startsAt': '2026-11-24T08:00:00Z', 'endsAt': '2026-11-25T08:00:00Z',
              'intentId': 'create-notice-test-001'}
    assert client.post('/api/v1/staff/notices', json=create, headers=user).status_code == 403
    result = client.post('/api/v1/staff/notices', json=create, headers=staff)
    assert result.status_code == 200 and result.json()['state'] == 'draft'
    assert client.post('/api/v1/staff/notices', json=create, headers=staff).json() == result.json()
    assert client.post('/api/v1/staff/notices', json={**create, 'title': 'changed'}, headers=staff).status_code == 409
    assert '公告样例' not in client.get('/').text
    notice_id = result.json()['noticeId']
    endpoint = f'/api/v1/staff/notices/{notice_id}/actions'
    body = {'action': 'publish', 'expectedVersion': result.json()['version'], 'intentId': 'publish-notice-test-001'}
    published = client.post(endpoint, headers=staff, json=body)
    assert published.status_code == 200
    assert client.post(endpoint, headers=staff, json=body).json() == published.json()
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-24T07:59:59Z' WHERE key='stats_as_of'")
    assert '公告样例' not in client.get('/').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-24T08:00:00Z' WHERE key='stats_as_of'")
    page = client.get('/')
    assert '公告样例' in page.text and '&lt;script&gt;' in page.text and '<script>alert(1)</script>' not in page.text
    assert client.post(endpoint, headers=staff, json={'action': 'withdraw', 'expectedVersion': 1,
                       'intentId': 'stale-notice-test-001'}).status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-25T08:00:00Z' WHERE key='stats_as_of'")
    assert '公告样例' not in client.get('/').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-24T08:00:00Z' WHERE key='stats_as_of'")
    withdrawn = client.post(endpoint, headers=staff, json={'action': 'withdraw',
                            'expectedVersion': published.json()['version'], 'intentId': 'withdraw-notice-test-001'})
    assert withdrawn.status_code == 200 and '公告样例' not in client.get('/').text


def test_notice_invalid_dates_and_cookie_csrf(client):
    staff = login(client, 's1@campus.example')
    base = {'title': 'x', 'body': 'y', 'intentId': 'invalid-notice-test-001'}
    for starts, ends in [('bad', ''), ('2026-11-24T08:00:00', ''),
                         ('2026-11-25T08:00:00Z', '2026-11-24T08:00:00Z')]:
        response = client.post('/api/v1/staff/notices', headers=staff, json={**base, 'startsAt': starts, 'endsAt': ends})
        assert response.status_code == 422
    assert client.post('/api/v1/staff/notices', json=base).status_code == 403
    notice = client.post('/api/v1/staff/notices', headers=staff, json=base).json()
    assert client.post(f"/api/v1/staff/notices/{notice['noticeId']}/actions", headers=staff,
                       json={'action': [], 'expectedVersion': 1, 'intentId': 'invalid-notice-action-001'}).status_code == 422
    for invalid in [True, 1.5, '1.0', []]:
        assert client.post(f"/api/v1/staff/notices/{notice['noticeId']}/actions", headers=staff,
                           json={'action': 'publish', 'expectedVersion': invalid, 'intentId': 'invalid-notice-version-001'}).status_code == 422
    client.cookies.clear()
    assert client.get('/staff/notices').status_code == 401


def test_notice_time_offsets_are_normalized_to_utc(client):
    staff = login(client, 's1@campus.example')
    notice = client.post('/api/v1/staff/notices', headers=staff, json={
        'title': '北京时间公告', 'body': '从北京时间十六点开始', 'startsAt': '2026-11-24T16:00:00+08:00',
        'endsAt': '2026-11-25T16:00:00+08:00', 'intentId': 'offset-notice-create-001'}).json()
    result = client.post(f"/api/v1/staff/notices/{notice['noticeId']}/actions", headers=staff,
                         json={'action': 'publish', 'expectedVersion': 1, 'intentId': 'offset-notice-publish-001'})
    assert result.status_code == 200 and '北京时间公告' in client.get('/').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT starts_at,ends_at FROM site_notices WHERE id=?', (notice['noticeId'],)).fetchone() == (
            '2026-11-24T08:00:00Z', '2026-11-25T08:00:00Z')


def test_edit_version_conflict_and_republish(client):
    staff = login(client, 's1@campus.example')
    draft = client.post('/api/v1/staff/notices', headers=staff, json={
        'title': '旧标题', 'body': '旧正文', 'intentId': 'notice-edit-create-001'}).json()
    endpoint = f"/api/v1/staff/notices/{draft['noticeId']}/actions"
    save = {'action': 'save', 'title': '新标题', 'body': '新正文', 'startsAt': '', 'endsAt': '',
            'expectedVersion': 1, 'intentId': 'notice-save-test-001'}
    saved = client.post(endpoint, headers=staff, json=save)
    assert saved.status_code == 200
    assert client.post(endpoint, headers=staff, json=save).json() == saved.json()
    assert client.post(endpoint, headers=staff, json={**save, 'intentId': 'stale-save-test-001'}).status_code == 409
    published = client.post(endpoint, headers=staff, json={'action': 'publish', 'expectedVersion': 2,
                            'intentId': 'notice-edit-publish-001'})
    assert published.status_code == 200 and '新标题' in client.get('/').text and '旧标题' not in client.get('/').text
    withdrawn = client.post(endpoint, headers=staff, json={'action': 'withdraw', 'expectedVersion': 3,
                            'intentId': 'notice-edit-withdraw-001'})
    assert withdrawn.status_code == 200
    assert client.post(endpoint, headers=staff, json={'action': 'publish', 'expectedVersion': 4,
                       'intentId': 'notice-republish-test-001'}).status_code == 200
    assert '新标题' in client.get('/').text


def test_incompatible_notice_table_keeps_old_data(tmp_path):
    from site_app.db import SCHEMA, connect, init_db
    db_path = tmp_path / 'notice-conflict.sqlite'
    with connect(db_path) as db:
        db.executescript(SCHEMA)
        db.execute('CREATE TABLE site_notices (id INTEGER PRIMARY KEY, note TEXT)')
        db.execute("INSERT INTO site_notices(note) VALUES ('keep')")
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(db_path)
    with connect(db_path) as db:
        assert db.execute('SELECT note FROM site_notices').fetchone()['note'] == 'keep'
        assert 'reply_locked_at' not in {row['name'] for row in db.execute('PRAGMA table_info(topics)')}


def test_stale_web_edit_preserves_unsaved_text(client):
    staff = login(client, 's1@campus.example')
    notice = client.post('/api/v1/staff/notices', headers=staff, json={
        'title': '草稿', 'body': '原文', 'intentId': 'web-draft-create-001'}).json()
    page = client.get('/staff/notices')
    assert '预览已保存内容' in page.text and '原文' in page.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    response = client.post(f"/staff/notices/{notice['noticeId']}/actions", data={
        'csrf': csrf, 'action': 'save', 'title': '需要保留的新标题', 'body': '需要保留的正文',
        'expectedVersion': '0', 'intentId': 'stale-web-notice-001', 'startsAt': '', 'endsAt': ''})
    assert response.status_code == 409
    assert '需要保留的新标题' in response.text and '需要保留的正文' in response.text
    assert '先复制' in response.text and 'no-store' in response.headers['cache-control']


def test_two_staff_edits_with_same_version_have_one_winner(client):
    staff_a = login(client, 's1@campus.example')
    staff_b = login(client, 's2@campus.example')
    notice = client.post('/api/v1/staff/notices', headers=staff_a, json={
        'title': '并发草稿', 'body': '原文', 'intentId': 'concurrent-notice-create'}).json()
    barrier = threading.Barrier(2)
    def save(headers, title, intent):
        barrier.wait()
        return client.post(f"/api/v1/staff/notices/{notice['noticeId']}/actions", headers=headers, json={
            'action': 'save', 'title': title, 'body': '正文', 'expectedVersion': 1, 'intentId': intent})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        left = pool.submit(save, staff_a, '甲修改', 'notice-race-edit-a')
        right = pool.submit(save, staff_b, '乙修改', 'notice-race-edit-b')
        assert sorted((left.result().status_code, right.result().status_code)) == [200, 409]
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        title, version = db.execute('SELECT title,version FROM site_notices WHERE id=?', (notice['noticeId'],)).fetchone()
        assert title in {'甲修改', '乙修改'} and version == 2
