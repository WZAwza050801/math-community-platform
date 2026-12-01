import concurrent.futures
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.db import FTS, SCHEMA, connect, init_db, seed_demo
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'notifications.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'l184-notifications-isolated-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_pending_quote_does_not_notify_until_publication(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id='nt'")
        before = db.execute("SELECT COUNT(*) FROM notifications WHERE user_id='user-a'").fetchone()[0]
    payload = {'sourceMarkdown': '待审核引用通知样例', 'intentId': 'pending-notify-regression',
               'quoteRef': {'topicId': 102, 'postNumber': 3}}
    response = client.post('/api/v1/discussions/102/replies', headers=actor, json=payload)
    assert response.status_code == 200 and response.json()['state'] == 'pending'
    post_id = response.json()['postId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE user_id='user-a'").fetchone()[0] == before
    from site_app.publication_notifications import emit_reply_notifications
    with connect(client.app.state.settings.db_path) as db:
        emit_reply_notifications(db, post_id)
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE user_id='user-a'").fetchone()[0] == before
        db.execute("UPDATE posts SET state='published' WHERE id=?", (post_id,))
        emit_reply_notifications(db, post_id)
        emit_reply_notifications(db, post_id)
        notices = db.execute("SELECT kind,event_key FROM notifications WHERE user_id='user-a' AND event_key=?", (f'reply:{post_id}',)).fetchall()
        assert len(notices) == 1 and notices[0]['kind'] == 'reply'


def test_public_reply_notifies_topic_and_quote_authors_once(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) VALUES (987654,102,50,'user-u','可引用原文','published','2026-01-01',1)")
    payload = {'sourceMarkdown': '已公开回复', 'intentId': 'published-notify-regression',
               'quoteRef': {'topicId': 102, 'postNumber': 50}}
    response = client.post('/api/v1/discussions/102/replies', headers=actor, json=payload)
    assert response.status_code == 200 and response.json()['state'] == 'published'
    assert client.post('/api/v1/discussions/102/replies', headers=actor, json=payload).json() == response.json()
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute('SELECT user_id,kind,event_key FROM notifications WHERE event_key=? ORDER BY user_id',
                          (f"reply:{response.json()['postId']}",)).fetchall()
    assert rows == [('user-a', 'reply', f"reply:{response.json()['postId']}"),
                    ('user-u', 'reply', f"reply:{response.json()['postId']}")]
    login(client, 'lin.an@campus.example')
    item = next(item for item in client.get('/api/v1/me/notifications').json()['items']
                if item['postNumber'] == response.json()['postNumber'])
    assert set(item) == {'id', 'body', 'topicId', 'postNumber', 'read'}


@pytest.mark.parametrize('mode', ['blocked_by_recipient', 'blocked_by_sender', 'closed', 'self'])
def test_recipient_closed_blocked_or_self_is_not_notified(client, mode):
    actor = login(client, 'lin.an@campus.example' if mode == 'self' else 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
        if mode == 'blocked_by_recipient':
            db.execute("INSERT INTO blocks VALUES ('user-a','user-b')")
        elif mode == 'blocked_by_sender':
            db.execute("INSERT INTO blocks VALUES ('user-b','user-a')")
        elif mode == 'closed':
            db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-a'")
    response = client.post('/api/v1/discussions/102/replies', headers=actor,
                           json={'sourceMarkdown': '受屏蔽时的公开回复', 'intentId': 'blocked-notify-regression'})
    assert response.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM notifications WHERE event_key=?', (f"reply:{response.json()['postId']}",)).fetchone()[0] == 0


def test_replayed_publication_does_not_notify_withdrawn_source_author(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id='nt'")
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) VALUES (987654,102,50,'user-u','可引用原文','published','2026-01-01',1)")
    response = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': '稍后公开', 'intentId': 'withdrawn-source-notify', 'quoteRef': {'topicId': 102, 'postNumber': 50}})
    assert response.status_code == 200 and response.json()['state'] == 'pending'
    from site_app.publication_notifications import emit_reply_notifications
    with connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE id=987654")
        db.execute("UPDATE posts SET state='published' WHERE id=?", (response.json()['postId'],))
        emit_reply_notifications(db, response.json()['postId'])
        recipients = [row['user_id'] for row in db.execute('SELECT user_id FROM notifications WHERE event_key=?',
                                                            (f"reply:{response.json()['postId']}",))]
    assert recipients == ['user-a']


def test_concurrent_event_replay_is_idempotent(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
    response = client.post('/api/v1/discussions/102/replies', headers=actor,
                           json={'sourceMarkdown': '并发通知样例', 'intentId': 'concurrent-notify-sample'})
    post_id = response.json()['postId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM notifications WHERE event_key=?', (f'reply:{post_id}',))
    from site_app.publication_notifications import emit_reply_notifications
    barrier = threading.Barrier(2)
    def replay():
        with connect(client.app.state.settings.db_path) as db:
            barrier.wait()
            db.execute('BEGIN IMMEDIATE')
            return emit_reply_notifications(db, post_id)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(replay) for _ in range(2)]
        assert sorted(future.result() for future in futures) == [0, 1]
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM notifications WHERE event_key=?', (f'reply:{post_id}',)).fetchone()[0] == 1


def test_legacy_pending_quote_notice_is_not_visible_or_counted(client):
    login(client, 'lin.an@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) VALUES (987655,102,55,'user-b','待审内容','pending','2026-01-01',1)")
        db.execute("INSERT INTO notifications (id,user_id,body,topic_id,post_number,created_at) VALUES ('legacy-pending','user-a','有人引用了你的楼层并提出质疑。',102,55,'2026-01-01')")
    api = client.get('/api/v1/me/notifications').json()['items']
    assert all(item['id'] != 'legacy-pending' for item in api)
    page = client.get('/account/notifications')
    assert 'legacy-pending' not in page.text and '有人引用了你的楼层并提出质疑。' not in page.text
    assert '站内通知（1）' not in client.get('/account').text
    assert client.post('/api/v1/me/notifications/legacy-pending/read').status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE id=987655")
    assert any(item['id'] == 'legacy-pending' for item in client.get('/api/v1/me/notifications').json()['items'])


def test_legacy_pending_quote_is_reused_when_published(client):
    with connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,quote_topic_id,quote_post_number,version) VALUES (987655,102,55,'user-b','待审内容','pending','2026-01-01',102,3,1)")
        db.execute("INSERT INTO notifications (id,user_id,body,topic_id,post_number,read_at,created_at) VALUES ('legacy-pending','user-a','有人引用了你的楼层并提出质疑。',102,55,'2026-01-02','2026-01-01')")
        db.execute("UPDATE posts SET state='published' WHERE id=987655")
        from site_app.publication_notifications import emit_reply_notifications
        emit_reply_notifications(db, 987655)
        emit_reply_notifications(db, 987655)
        rows = db.execute("SELECT id,kind,event_key,read_at FROM notifications WHERE user_id='user-a' AND topic_id=102 AND post_number=55").fetchall()
        assert len(rows) == 1 and tuple(rows[0]) == ('legacy-pending', 'reply', 'reply:987655', '2026-01-02')


def test_duplicate_legacy_rows_are_retained_but_do_not_reappear(client):
    login(client, 'lin.an@campus.example')
    with connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,quote_topic_id,quote_post_number,version) VALUES (987655,102,55,'user-b','公开内容','published','2026-01-01',102,3,1)")
        for notice_id, created in [('legacy-one', '2026-01-01'), ('legacy-two', '2026-01-02')]:
            db.execute("INSERT INTO notifications (id,user_id,body,topic_id,post_number,created_at) VALUES (?,'user-a','有人引用了你的楼层并提出质疑。',102,55,?)", (notice_id, created))
        from site_app.publication_notifications import emit_reply_notifications
        emit_reply_notifications(db, 987655)
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE topic_id=102 AND post_number=55").fetchone()[0] == 2
    visible = [item['id'] for item in client.get('/api/v1/me/notifications').json()['items'] if item['postNumber'] == 55]
    assert visible == ['legacy-one']


def test_withdrawn_publication_notice_is_hidden_but_system_notice_remains(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
    response = client.post('/api/v1/discussions/102/replies', headers=actor,
                           json={'sourceMarkdown': '公开后撤回', 'intentId': 'withdraw-notice-sample'})
    post_id = response.json()['postId']
    login(client, 'lin.an@campus.example')
    notices = client.get('/api/v1/me/notifications').json()['items']
    notice = next(item for item in notices if item['postNumber'] == response.json()['postNumber'])
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE id=?", (post_id,))
        db.execute("INSERT INTO notifications (id,user_id,body,created_at) VALUES ('old-system','user-a','历史系统通知','2026-01-01')")
    items = client.get('/api/v1/me/notifications').json()['items']
    assert all(item['id'] != notice['id'] for item in items)
    assert any(item['id'] == 'old-system' and item['body'] == '历史系统通知' for item in items)
    assert client.post(f"/api/v1/me/notifications/{notice['id']}/read").status_code == 404


def test_later_block_hides_existing_reply_notice_and_unread_count(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
    response = client.post('/api/v1/discussions/102/replies', headers=actor,
                           json={'sourceMarkdown': '屏蔽前公开的回复', 'intentId': 'later-block-notice'})
    login(client, 'lin.an@campus.example')
    notice = next(item for item in client.get('/api/v1/me/notifications').json()['items']
                  if item['postNumber'] == response.json()['postNumber'])
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO blocks VALUES ('user-a','user-b')")
    assert all(item['id'] != notice['id'] for item in client.get('/api/v1/me/notifications').json()['items'])
    assert notice['id'] not in client.get('/account/notifications').text
    assert '站内通知（1）' not in client.get('/account').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM blocks')
    assert any(item['id'] == notice['id'] for item in client.get('/api/v1/me/notifications').json()['items'])


def test_mark_read_is_idempotent_and_owned_by_current_account(client):
    actor = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
    response = client.post('/api/v1/discussions/102/replies', headers=actor,
                           json={'sourceMarkdown': '已读幂等样例', 'intentId': 'mark-read-notice-sample'})
    a = login(client, 'lin.an@campus.example')
    notice = next(item for item in client.get('/api/v1/me/notifications').json()['items']
                  if item['postNumber'] == response.json()['postNumber'])
    endpoint = f"/api/v1/me/notifications/{notice['id']}/read"
    assert client.post(endpoint, headers=actor).status_code == 404
    assert client.post(endpoint, headers=a).json() == {'id': notice['id'], 'read': True}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        first = db.execute('SELECT read_at FROM notifications WHERE id=?', (notice['id'],)).fetchone()[0]
    assert client.post(endpoint, headers=a).json() == {'id': notice['id'], 'read': True}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT read_at FROM notifications WHERE id=?', (notice['id'],)).fetchone()[0] == first


def test_legacy_notification_migration_preserves_rows_and_unique_events(tmp_path):
    path = tmp_path / 'legacy.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.executescript(FTS)
        seed_demo(db)
        db.execute("INSERT INTO notifications (id,user_id,body,created_at) VALUES ('old-notice','user-a','历史通知','2026-01-01')")
    barrier = threading.Barrier(2)
    def upgrade():
        barrier.wait()
        init_db(path)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(upgrade) for _ in range(2)]
        for future in futures:
            future.result()
    init_db(path)
    with connect(path) as db:
        old = db.execute("SELECT body,kind,event_key FROM notifications WHERE id='old-notice'").fetchone()
        assert tuple(old) == ('历史通知', 'legacy', None)
        db.execute("INSERT INTO notifications (id,user_id,body,created_at,kind,event_key) VALUES ('one','user-a','提示','2026-01-01','reply','reply:55')")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO notifications (id,user_id,body,created_at,kind,event_key) VALUES ('two','user-a','提示','2026-01-01','reply','reply:55')")
        db.execute("INSERT INTO notifications (id,user_id,body,created_at,kind,event_key) VALUES ('three','user-b','提示','2026-01-01','reply','reply:55')")


def test_migration_rejects_conflicting_index_without_discarding_history(tmp_path):
    path = tmp_path / 'custom-index.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.executescript(FTS)
        seed_demo(db)
        db.execute('CREATE INDEX notifications_user_event ON notifications(user_id)')
        db.execute("INSERT INTO notifications (id,user_id,body,created_at) VALUES ('old-notice','user-a','历史通知','2026-01-01')")
    with pytest.raises(RuntimeError, match='通知.*索引'):
        init_db(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT body FROM notifications WHERE id='old-notice'").fetchone()[0] == '历史通知'
        assert 'event_key' not in {row[1] for row in db.execute('PRAGMA table_info(notifications)')}


@pytest.mark.parametrize('custom_column', ["kind TEXT", "event_key TEXT NOT NULL DEFAULT ''"])
def test_migration_rejects_incompatible_existing_notification_columns(tmp_path, custom_column):
    path = tmp_path / 'custom-columns.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.executescript(FTS)
        seed_demo(db)
        db.execute('ALTER TABLE notifications ADD COLUMN ' + custom_column)
        db.execute("INSERT INTO notifications (id,user_id,body,created_at) VALUES ('old-notice','user-a','历史通知','2026-01-01')")
    with pytest.raises(RuntimeError, match='通知.*字段'):
        init_db(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT body FROM notifications WHERE id='old-notice'").fetchone()[0] == '历史通知'
