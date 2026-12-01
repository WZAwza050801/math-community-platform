import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.discussion_window import discussion_window
from site_app.main import create_app
from site_app.read_api import discussion_detail
from site_app.reply_visibility import can_reveal


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / 'visibility-cache.sqlite'
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(path))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'visibility-cache-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()):
        with sqlite3.connect(path) as db:
            db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND author_id='user-b'")
            db.execute("UPDATE posts SET author_id='user-b',source_markdown='public reply' WHERE topic_id=102 AND post_number=2")
            db.execute("UPDATE posts SET source_markdown='[replyview]LOCAL_SECRET[/replyview]' WHERE topic_id=102 AND post_number=3")
            for number in range(30, 55):
                author = 'user-a' if number % 2 else 'user-r'
                db.execute("""INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version)
                    VALUES (102,?,?,?,'published','2026-11-28',1)""",
                    (number, author, f'[replyview]LOCAL_{number}[/replyview]'))
        yield path


def read(path, handle, *, window=False):
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        viewer = db.execute('SELECT * FROM users WHERE handle=?', (handle,)).fetchone()
        statements = []
        db.set_trace_callback(statements.append)
        db.execute('BEGIN')
        if window:
            result = discussion_window(db, 'http://127.0.0.1', 102, post_number=30, limit=50, viewer=viewer)
        else:
            result = discussion_detail(db, 'http://127.0.0.1', 102, post_number=None, forum_ok=True, viewer=viewer)
        return result, [s for s in statements if 'SELECT 1 FROM posts WHERE topic_id=' in s]


@pytest.mark.parametrize('window', [False, True])
@pytest.mark.parametrize('handle,visible', [('qiao-bei', True), ('wei-wei', False)])
def test_one_topic_permission_query_for_many_restricted_floors(db_path, window, handle, visible):
    result, statements = read(db_path, handle, window=window)
    assert len(statements) == 1
    assert ('LOCAL_SECRET' in str(result)) is visible
    assert ('LOCAL_31' in str(result)) is visible


def test_cross_topic_quotes_keep_independent_permissions_and_own_author_access(db_path):
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE posts SET author_id='user-a',source_markdown='[replyview]OTHER_SECRET[/replyview]',version=1 WHERE topic_id=101 AND post_number=1")
        db.execute("UPDATE posts SET author_id='user-b',source_markdown='[replyview]OWN_SECRET[/replyview]',version=1 WHERE topic_id=103 AND post_number=1")
        db.execute("""UPDATE posts SET source_markdown=':floor[101:1:1]: :floor[103:1:1]:',
            quote_topic_id=101,quote_post_number=1,quote_excerpt='OTHER_SECRET',quote_source_version=1
            WHERE topic_id=102 AND post_number=4""")
    result, statements = read(db_path, 'qiao-bei')
    assert len(statements) == 2
    assert 'LOCAL_SECRET' in str(result)
    assert 'OWN_SECRET' in str(result)
    assert 'OTHER_SECRET' not in str(result)


def test_new_request_rechecks_withdrawal_and_author_staff_exceptions(db_path):
    assert 'LOCAL_SECRET' in str(read(db_path, 'qiao-bei')[0])
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=2")
    assert 'LOCAL_SECRET' not in str(read(db_path, 'qiao-bei')[0])
    assert 'LOCAL_SECRET' in str(read(db_path, 'lin-an')[0])
    assert 'LOCAL_SECRET' in str(read(db_path, 'shen-yi')[0])
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE posts SET state='pending' WHERE topic_id=102 AND post_number=2")
    assert 'LOCAL_SECRET' not in str(read(db_path, 'qiao-bei')[0])
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=2")
    assert 'LOCAL_SECRET' in str(read(db_path, 'qiao-bei')[0])


def test_cache_keys_viewer_and_topic_and_never_overrides_author_or_staff(db_path):
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        users = {row['handle']: row for row in db.execute('SELECT * FROM users')}
        cache = {}
        assert not can_reveal(db, users['wei-wei'], 102, 'user-a', reply_cache=cache)
        assert can_reveal(db, users['qiao-bei'], 102, 'user-a', reply_cache=cache)
        assert not can_reveal(db, users['qiao-bei'], 101, 'user-a', reply_cache=cache)
        assert can_reveal(db, users['wei-wei'], 102, 'user-u', reply_cache=cache)
        assert can_reveal(db, users['shen-yi'], 102, 'user-a', reply_cache=cache)
        closed = dict(users['qiao-bei'])
        closed['closed'] = 1
        assert not can_reveal(db, closed, 102, 'user-a', reply_cache=cache)
