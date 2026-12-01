import re
import sqlite3
import html

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'inbox.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'inbox-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email='lin.an@campus.example'):
    result = client.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False)
    assert result.status_code == 303


def seed(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.executemany('INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind,read_at) VALUES (?,?,?,?,?,?,?,?)', [
            ('inbox-reply', 'user-a', '回复样例', 102, 3, '2026-11-28T08:00:01Z', 'reply', None),
            ('inbox-mention', 'user-a', '提及样例', 102, 3, '2026-11-28T08:00:02Z', 'mention', None),
            ('inbox-review', 'user-a', '审核样例', None, None, '2026-11-28T08:00:03Z', 'review', None),
            ('inbox-system', 'user-a', '系统样例', None, None, '2026-11-28T08:00:04Z', 'legacy', '2026-11-28T09:00:00Z'),
            ('inbox-other', 'user-b', '其他账号消息', None, None, '2026-11-28T08:00:05Z', 'legacy', None),
        ])


def test_empty_states_distinguish_filters_from_query_errors(client):
    login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("DELETE FROM notifications WHERE user_id='user-a'")
    assert '还没有通知。' in client.get('/account/notifications').text
    seed(client)
    unread = client.get('/account/notifications?kind=system&unread=1')
    assert unread.status_code == 200 and '当前筛选条件下没有未读通知。' in unread.text
    assert '还没有通知。' not in unread.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("DELETE FROM notifications WHERE user_id='user-a' AND kind='mention'")
    filtered = client.get('/account/notifications?kind=mention')
    assert '当前筛选条件下没有通知。' in filtered.text
    assert '还没有通知。' not in filtered.text
    invalid = client.get('/account/notifications?unread=invalid')
    assert invalid.status_code == 422 and '通知筛选条件无效。' in invalid.text
    assert '还没有通知。' not in invalid.text
    stale = client.get('/account/notifications?after=inbox-other')
    assert stale.status_code == 409 and '还没有通知。' not in stale.text


def test_inbox_filters_unread_and_rechecks_source_visibility(client):
    login(client)
    seed(client)
    page = client.get('/account/notifications?kind=reply&unread=1')
    assert '回复样例' in page.text and '提及样例' not in page.text and '其他账号消息' not in page.text
    assert 'private' in page.headers['cache-control']
    assert '提及样例' in client.get('/account/notifications?kind=mention').text
    assert '系统样例' not in client.get('/account/notifications?kind=system&unread=1').text
    count = client.get('/api/v1/me/notifications/summary')
    assert count.status_code == 200 and count.json()['count'] >= 3
    assert count.headers['cache-control'] == 'private, no-store'
    assert {'reply', 'mention', 'review', 'system'} <= {item['kind'] for item in client.get('/api/v1/me/notifications?includeKind=true').json()['items']}
    extended = {item['id']: item for item in client.get('/api/v1/me/notifications?includeKind=true&includeTargetState=true').json()['items']}
    assert extended['inbox-reply']['targetState'] == 'available'
    assert extended['inbox-review']['targetState'] == 'private'
    assert extended['inbox-system']['targetState'] == 'none'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    hidden = client.get('/account/notifications')
    assert '回复样例' not in hidden.text and '提及样例' not in hidden.text


def test_notification_read_form_requires_session_csrf_and_is_idempotent(client):
    login(client)
    seed(client)
    page = client.get('/account/notifications')
    token = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    url = '/account/notifications/inbox-review/read'
    assert client.post(url, follow_redirects=False).status_code == 403
    assert client.post(url, data={'csrf': token}, follow_redirects=False).status_code == 303
    assert client.post(url, data={'csrf': token}, follow_redirects=False).status_code == 303
    assert '审核样例' not in client.get('/account/notifications?kind=review&unread=1').text


def test_notification_cursor_never_exposes_another_users_data(client):
    login(client)
    seed(client)
    response = client.get('/account/notifications?after=inbox-other')
    assert response.status_code == 409
    assert '其他账号消息' not in response.text


def test_notification_pages_have_no_duplicates_or_missing_items(client):
    login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.executemany('INSERT INTO notifications(id,user_id,body,created_at,kind) VALUES (?,?,?,?,?)', [
            (f'page-{number:02}', 'user-a', f'分页通知 {number:02}', '2026-11-28T08:00:00Z', 'review')
            for number in range(35)
        ])
    first = client.get('/account/notifications?kind=review')
    next_href = html.unescape(re.search(r'href="([^"]+)">更早的通知', first.text).group(1))
    second = client.get('/account/notifications' + next_href)
    assert second.status_code == 200
    first_ids = set(re.findall(r'/account/notifications/(page-\d+)/read', first.text))
    second_ids = set(re.findall(r'/account/notifications/(page-\d+)/read', second.text))
    assert len(first_ids) == 30 and len(second_ids) == 5 and not first_ids & second_ids
