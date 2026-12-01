import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'closure-tokens.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-closure-token-secret')
    with TestClient(create_app()) as instance:
        yield instance


def setup_tokens(client):
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        own = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        other = db.execute("SELECT forum_user_id FROM users WHERE email='qiao.bei@outside.example'").fetchone()[0]
        db.execute("INSERT INTO email_tokens(token,forum_user_id,purpose,expires_at) VALUES('closure-own-token',?,'verify','2999-01-01T00:00:00Z')", (own,))
        db.execute("INSERT INTO email_tokens(token,forum_user_id,purpose,expires_at) VALUES('closure-other-token',?,'verify','2999-01-01T00:00:00Z')", (other,))
    assert client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).status_code == 200
    return own, other


def close(client):
    return client.post('/api/v1/account/closure', json={'email': 'lin.an@campus.example',
        'password': 'fixture-password', 'confirmation': '注销社区账号', 'intentId': 'closure-token-test-01'})


def test_closure_removes_only_own_verification_tokens(client):
    own, other = setup_tokens(client)
    assert close(client).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT count(*) FROM email_tokens WHERE forum_user_id=?', (own,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM email_tokens WHERE forum_user_id=? AND token='closure-other-token'", (other,)).fetchone()[0] == 1
    assert client.post('/api/v1/auth/verify', json={'token': 'closure-own-token'}).status_code == 400


def seed_private_activity(client, own, other):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        community = db.execute("SELECT id FROM communities WHERE visibility='public' LIMIT 1").fetchone()[0]
        post = db.execute("SELECT topic_id,post_number FROM posts WHERE state='published' LIMIT 1").fetchone()
        assert post
        db.execute("UPDATE users SET bio='PRIVATE-BIO',research_areas='[\"代数\"]',roles='[\"member\",\"staff\"]',"
                   "campus_badge_visible=1 WHERE forum_user_id=?", (own,))
        for user in (own, other):
            db.execute("INSERT OR IGNORE INTO community_follows(user_id,community_id,created_at) VALUES(?,?,'2026')", (user, community))
            db.execute("INSERT OR IGNORE INTO bookmark_groups(user_id,id,name,name_key,created_at) "
                       "VALUES(?,'closure-group','注销测试','closure-group','2026')", (user,))
            db.execute("INSERT OR REPLACE INTO topic_bookmarks(user_id,topic_id,group_id,created_at) VALUES(?,?,'closure-group','2026')", (user, post[0]))
            db.execute('INSERT OR IGNORE INTO likes(user_id,topic_id,post_number) VALUES(?,?,?)', (user, *post))
            db.execute("INSERT INTO notifications(id,user_id,body,created_at,kind) VALUES(?,?,'private','2026','system')", ('closure-' + user, user))
        db.execute("INSERT OR IGNORE INTO user_follows(user_id,target_id,created_at) VALUES(?,?,'2026')", (own, other))
        db.execute("INSERT OR IGNORE INTO user_follows(user_id,target_id,created_at) VALUES(?,?,'2026')", (other, own))
        db.execute('INSERT OR IGNORE INTO blocks(blocker_id,blocked_id) VALUES(?,?)', (own, other))
        db.execute('INSERT OR IGNORE INTO blocks(blocker_id,blocked_id) VALUES(?,?)', (other, own))
        posts = db.execute('SELECT count(*) FROM posts WHERE author_id=?', (own,)).fetchone()[0]
    return post, posts


def test_closure_cleans_owned_private_activity_but_preserves_other_people(client):
    own, other = setup_tokens(client)
    post, post_count = seed_private_activity(client, own, other)
    page = client.get('/account/closure')
    assert '收藏' in page.text and '邮箱' in page.text and '研究' in page.text
    assert close(client).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        for table, column in [('community_follows', 'user_id'), ('user_follows', 'user_id'),
                              ('topic_bookmarks', 'user_id'), ('bookmark_groups', 'user_id'),
                              ('likes', 'user_id'), ('notifications', 'user_id'), ('blocks', 'blocker_id')]:
            assert db.execute(f'SELECT count(*) FROM {table} WHERE {column}=?', (own,)).fetchone()[0] == 0
            assert db.execute(f'SELECT count(*) FROM {table} WHERE {column}=?', (other,)).fetchone()[0] >= 1
        assert db.execute('SELECT count(*) FROM posts WHERE author_id=?', (own,)).fetchone()[0] == post_count
        assert db.execute('SELECT count(*) FROM likes WHERE user_id=? AND topic_id=? AND post_number=?', (other, *post)).fetchone()[0] == 1
        profile = db.execute('SELECT bio,research_areas,roles,campus_badge_visible,email,password_hash FROM users WHERE forum_user_id=?', (own,)).fetchone()
        assert profile[:4] == ('', '[]', '[]', 0) and profile[4] and profile[5]
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO bookmark_groups(user_id,id,name,name_key,created_at) VALUES(?, 'late', '迟到记录', 'late', '2026')", (own,))
        db.execute("INSERT INTO notifications(id,user_id,body,created_at,kind) VALUES('late-notice',?,'late','2026','system')", (own,))
    retry = close(client)
    assert retry.status_code == 200 and retry.json()['duplicate']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT count(*) FROM bookmark_groups WHERE user_id=?', (own,)).fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM notifications WHERE user_id=?', (own,)).fetchone()[0] == 0


def test_private_cleanup_failure_rolls_back_everything(client):
    own, other = setup_tokens(client)
    seed_private_activity(client, own, other)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("CREATE TRIGGER fail_closure_bookmarks BEFORE DELETE ON bookmark_groups "
                   "WHEN OLD.id='closure-group' BEGIN SELECT RAISE(ABORT,'synthetic cleanup failure'); END")
    with pytest.raises(sqlite3.IntegrityError, match='synthetic cleanup failure'):
        close(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT closed,bio FROM users WHERE forum_user_id=?', (own,)).fetchone() == (0, 'PRIVATE-BIO')
        assert db.execute('SELECT count(*) FROM topic_bookmarks WHERE user_id=?', (own,)).fetchone()[0] > 0
        assert db.execute('SELECT count(*) FROM sessions WHERE forum_user_id=?', (own,)).fetchone()[0] > 0
        assert db.execute('SELECT count(*) FROM account_closures WHERE forum_user_id=?', (own,)).fetchone()[0] == 0


def test_closed_account_does_not_receive_new_system_notifications(client):
    from site_app.writes import _notify
    own, other = setup_tokens(client)
    assert close(client).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        _notify(db, own, 'closed-marker', None, None)
        _notify(db, other, 'active-marker', None, None)
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id=? AND body='closed-marker'", (own,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id=? AND body='active-marker'", (other,)).fetchone()[0] == 1


def test_closure_clears_only_own_current_avatar_and_advances_version(client):
    own, other = setup_tokens(client)
    page = client.get('/account/closure')
    assert page.status_code == 200 and '当前站内头像将被清除' in page.text and '历史备份不会自动清除' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('INSERT INTO user_avatars(user_id,content,version) VALUES(?,?,?)', (own, b'own-avatar', 4))
        db.execute('INSERT INTO user_avatars(user_id,content,version) VALUES(?,?,?)', (other, b'other-avatar', 7))
    assert close(client).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT content,version FROM user_avatars WHERE user_id=?', (own,)).fetchone() == (None, 5)
        assert db.execute('SELECT content,version FROM user_avatars WHERE user_id=?', (other,)).fetchone() == (b'other-avatar', 7)


def test_closure_clears_avatar_even_when_version_is_at_integer_limit(client):
    own, _ = setup_tokens(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('INSERT INTO user_avatars(user_id,content,version) VALUES(?,?,?)',
                   (own, b'avatar-at-limit', 9223372036854775807))
    assert close(client).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT content,version,typeof(version) FROM user_avatars WHERE user_id=?',
                          (own,)).fetchone() == (None, 9223372036854775807, 'integer')


def test_token_cleanup_failure_rolls_back_closure(client):
    own, _ = setup_tokens(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('INSERT INTO user_avatars(user_id,content,version) VALUES(?,?,?)', (own, b'rollback-avatar', 4))
        db.execute("CREATE TRIGGER fail_token_delete BEFORE DELETE ON email_tokens "
                   "WHEN OLD.token='closure-own-token' BEGIN SELECT RAISE(ABORT,'synthetic token failure'); END")
    with pytest.raises(sqlite3.IntegrityError, match='synthetic token failure'):
        close(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT closed FROM users WHERE forum_user_id=?', (own,)).fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM sessions WHERE forum_user_id=?', (own,)).fetchone()[0] > 0
        assert db.execute('SELECT count(*) FROM account_closures WHERE forum_user_id=?', (own,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM email_tokens WHERE token='closure-own-token'").fetchone()[0] == 1
        assert db.execute('SELECT content,version FROM user_avatars WHERE user_id=?', (own,)).fetchone() == (b'rollback-avatar', 4)


def test_legacy_closed_account_cannot_use_or_keep_token_after_retry(client):
    own, other = setup_tokens(client)
    assert close(client).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO email_tokens(token,forum_user_id,purpose,expires_at) VALUES('closure-legacy-token',?,'verify','2999-01-01T00:00:00Z')", (own,))
        db.execute('INSERT INTO user_avatars(user_id,content,version) VALUES(?,?,?)', (own, b'legacy-avatar', 5))
    assert client.post('/api/v1/auth/verify', json={'token': 'closure-legacy-token'}).status_code == 400
    retry = close(client)
    assert retry.status_code == 200 and retry.json()['duplicate']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT count(*) FROM email_tokens WHERE forum_user_id=?', (own,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM email_tokens WHERE forum_user_id=? AND token='closure-other-token'", (other,)).fetchone()[0] == 1
        assert db.execute('SELECT content,version FROM user_avatars WHERE user_id=?', (own,)).fetchone() == (None, 6)
    assert close(client).json()['duplicate']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT content,version FROM user_avatars WHERE user_id=?', (own,)).fetchone() == (None, 6)
