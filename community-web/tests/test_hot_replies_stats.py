import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'hot-replies.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-hot-replies-secret')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            for number, state, count in [(100, 'published', 3), (101, 'published', 2),
                                         (102, 'pending', 4), (103, 'withdrawn', 4)]:
                db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                           "VALUES (?,102,?,'user-a',?,?, '2026-11-20T00:00:00Z',1)",
                           (980000 + number, number, f'索引样例{number}', state))
                for actor in ['user-a', 'user-b', 'user-s1', 'user-s2'][:count]:
                    db.execute('INSERT INTO likes (user_id,topic_id,post_number) VALUES (?,102,?)', (actor, number))
        yield instance


def test_hot_reply_index_only_links_current_public_replies(client):
    page = client.get('/discussions/102?window=1')
    assert page.status_code == 200
    assert '热门回复' in page.text
    ids = re.findall(r'data-hot-reply="(\d+)"', page.text)
    assert ids[:2] == ['100', '101']
    assert '102' not in ids and '103' not in ids
    assert '/discussions/102?postNumber=100#post-100' in page.text
    target = client.get('/discussions/102?postNumber=100')
    assert target.status_code == 200 and 'id="post-100"' in target.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=100")
    ids = re.findall(r'data-hot-reply="(\d+)"', client.get('/discussions/102?window=1').text)
    assert '100' not in ids and '101' in ids


def test_public_counts_match_existing_public_read_models(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        communities = db.execute("SELECT COUNT(*) FROM communities WHERE visibility='public'").fetchone()[0]
        problems = db.execute('SELECT COUNT(*) FROM problems').fetchone()[0]
    page = client.get('/')
    assert f'公开专题：{communities}' in page.text and f'公开问题：{problems}' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET visibility='private' WHERE id='nt'")
    assert f'公开专题：{communities - 1}' in client.get('/').text
    down = client.get('/', headers={'X-Demo-Forum': 'down'})
    assert '公开专题：' not in down.text and f'公开问题：{problems}' in down.text


def test_incompatible_likes_index_is_not_replaced(tmp_path):
    from site_app.db import SCHEMA, connect, init_db
    path = tmp_path / 'likes-index-conflict.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.execute('CREATE INDEX likes_topic_post ON likes(user_id)')
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(path)
    with connect(path) as db:
        assert [row['name'] for row in db.execute('SELECT name FROM pragma_index_info(?)', ('likes_topic_post',))] == ['user_id']
        assert 'reply_locked_at' not in {row['name'] for row in db.execute('PRAGMA table_info(topics)')}


def test_tied_reply_scores_are_stable_and_empty_index_disappears(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("DELETE FROM likes WHERE topic_id=102 AND post_number=100 AND user_id='user-s1'")
        db.execute("UPDATE posts SET source_markdown='[replyview]索引不得暴露的内容[/replyview]' WHERE topic_id=102 AND post_number=100")
    page = client.get('/discussions/102?window=1').text
    ids = re.findall(r'data-hot-reply="(\d+)"', page)
    assert ids[:2] == ['100', '101'] and '索引不得暴露的内容' not in page
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM likes WHERE topic_id=102')
    assert 'data-hot-reply=' not in client.get('/discussions/102?window=1').text
