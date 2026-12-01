import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'quote.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'quote-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client):
    response = client.post('/api/v1/auth/login', json={
        'email': 'qiao.bei@outside.example', 'password': 'fixture-password',
    })
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def other_public_floor(db):
    return db.execute('''
        SELECT t.id, p.post_number, p.source_markdown
        FROM topics t JOIN communities c ON c.id=t.community_id
        JOIN posts p ON p.topic_id=t.id
        WHERE t.id != 102 AND t.community_id != (SELECT community_id FROM topics WHERE id=102)
          AND t.state='published' AND t.visibility='public' AND c.visibility='public'
          AND p.state='published' AND length(p.source_markdown)>0
        ORDER BY t.id, p.post_number LIMIT 1
    ''').fetchone()


@pytest.mark.parametrize('mode', ['community', 'topic', 'withdrawn', 'floor'])
def test_reply_cannot_quote_nonpublic_source(client, mode):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        source = other_public_floor(db)
        assert source is not None
        topic, number, text = source
        if mode == 'community':
            db.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=?)", (topic,))
        elif mode == 'topic':
            db.execute("UPDATE topics SET visibility='private' WHERE id=?", (topic,))
        elif mode == 'withdrawn':
            db.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (topic,))
        else:
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=?", (topic, number))
        before_posts = db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0]
        before_notices = db.execute('SELECT COUNT(*) FROM notifications').fetchone()[0]
        db.commit()
    response = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': '合成回复', 'intentId': 'quote-hidden-' + mode,
        'quoteRef': {'topicId': topic, 'postNumber': number},
    })
    assert response.status_code == 404
    assert text not in response.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0] == before_posts
        assert db.execute('SELECT COUNT(*) FROM notifications').fetchone()[0] == before_notices


def test_public_cross_topic_quote_and_duplicate_retry(client):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic, number, text = other_public_floor(db)
    body = {
        'sourceMarkdown': '合成跨讨论引用回复', 'intentId': 'quote-public-cross-topic',
        'quoteRef': {'topicId': topic, 'postNumber': number, 'excerpt': text[:8]},
    }
    first = client.post('/api/v1/discussions/102/replies', headers=headers, json=body)
    assert first.status_code == 200, first.text
    retry = client.post('/api/v1/discussions/102/replies', headers=headers, json=body)
    assert retry.status_code == 200
    assert retry.json() == first.json()
    posts = client.get('/api/v1/discussions/102').json()['posts']
    reply = next(post for post in posts if post['postNumber'] == first.json()['postNumber'])
    assert reply['quoteRef']['topicId'] == topic
    assert reply['quoteRef']['postNumber'] == number
    assert reply['quoteRef']['excerpt'] == text[:8]


def test_quote_displays_public_author_and_timestamp_only_while_source_visible(client):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic, number, text = other_public_floor(db)
        author, created = db.execute('''SELECT u.nickname, p.created_at FROM posts p
            JOIN users u ON u.forum_user_id=p.author_id
            WHERE p.topic_id=? AND p.post_number=?''', (topic, number)).fetchone()
    created_reply = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': '引用元数据测试', 'intentId': 'quote-metadata-l178',
        'quoteRef': {'topicId': topic, 'postNumber': number, 'excerpt': text[:8]},
    }).json()
    posts = client.get('/api/v1/discussions/102').json()['posts']
    quote = next(p for p in posts if p['postNumber'] == created_reply['postNumber'])['quoteRef']
    assert quote['author']['nickname'] == author
    assert quote['createdAt'] == created
    page = client.get('/discussions/102').text
    assert author in page and created in page
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=?", (topic, number))
        db.commit()
    posts = client.get('/api/v1/discussions/102').json()['posts']
    quote = next(p for p in posts if p['postNumber'] == created_reply['postNumber'])['quoteRef']
    assert quote.get('author') is None and quote.get('createdAt') is None


def test_html_shows_quote_and_hides_excerpt_after_source_withdrawal(client):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic, number, text = other_public_floor(db)
    excerpt = text[:8]
    created = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': '带引用的合成回复', 'intentId': 'quote-html-display',
        'quoteRef': {'topicId': topic, 'postNumber': number, 'excerpt': excerpt},
    })
    assert created.status_code == 200
    page = client.get('/discussions/102')
    assert f'引用讨论 {topic} 第 {number} 楼' in page.text
    assert f'/discussions/{topic}?postNumber={number}#post-{number}' in page.text
    assert excerpt in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=?", (topic, number))
        db.commit()
    page = client.get('/discussions/102')
    assert '引用来源已撤下或不可用' in page.text
    assert excerpt not in page.text
    assert f'/discussions/{topic}?postNumber={number}#post-{number}' not in page.text


def test_changed_quote_source_never_repeats_removed_excerpt_and_still_links_to_source(client):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic, number, text = other_public_floor(db)
    excerpt = text[:8]
    response = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': '仅供测试的引用回复', 'intentId': 'quote-source-changed',
        'quoteRef': {'topicId': topic, 'postNumber': number, 'excerpt': excerpt},
    })
    assert response.status_code == 200
    post_number = response.json()['postNumber']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=? AND post_number=?',
                   ('已改写的公开内容，不包含原来的摘录。', topic, number))
        db.commit()
    body = client.get('/api/v1/discussions/102').json()
    quote = next(post for post in body['posts'] if post['postNumber'] == post_number)['quoteRef']
    assert quote['state'] == 'visible' and quote['sourceChanged'] is True
    assert quote['excerpt'] is None and quote['topicId'] == topic and quote['postNumber'] == number
    page = client.get('/discussions/102')
    assert '原楼内容已变化，请查看原楼' in page.text
    assert excerpt not in page.text
    assert f'/discussions/{topic}?postNumber={number}#post-{number}' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=?", (topic, number))
        db.commit()
    quote = next(post for post in client.get('/api/v1/discussions/102').json()['posts']
                 if post['postNumber'] == post_number)['quoteRef']
    assert quote['state'] == 'withdrawn' and quote['excerpt'] is None


def test_quote_source_version_detects_changed_context_even_when_excerpt_remains(client):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic, number, text = other_public_floor(db)
    excerpt = text[:8]
    response = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': '只供测试的引用回复', 'intentId': 'quote-source-version-change',
        'quoteRef': {'topicId': topic, 'postNumber': number, 'excerpt': excerpt},
    })
    assert response.status_code == 200
    post_number = response.json()['postNumber']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=?, version=version+1 WHERE topic_id=? AND post_number=?',
                   ('语境已更正：' + excerpt, topic, number))
        db.commit()
    quote = next(post for post in client.get('/api/v1/discussions/102').json()['posts']
                 if post['postNumber'] == post_number)['quoteRef']
    assert quote['state'] == 'visible' and quote['sourceChanged'] is True
    assert quote['excerpt'] is None


def test_old_posts_schema_migrates_without_guessing_quote_source_version(tmp_path):
    from site_app.db import init_db

    path = tmp_path / 'old-quote.sqlite'
    init_db(path)
    with sqlite3.connect(path) as db:
        db.execute('ALTER TABLE posts DROP COLUMN quote_source_version')
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,"
                   "quote_topic_id,quote_post_number,quote_excerpt,version) VALUES "
                   "(1,101,1,'old-author','旧楼','published','2026-01-01',102,3,'旧摘录',1)")
    init_db(path)
    init_db(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT quote_excerpt, quote_source_version FROM posts WHERE id=1').fetchone() == ('旧摘录', None)


def test_legacy_quote_without_source_version_is_unverified_and_remains_stored(client):
    headers = login(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic, number, text = other_public_floor(db)
    excerpt = text[:8]
    response = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': '合成旧引用回复', 'intentId': 'quote-legacy-unknown',
        'quoteRef': {'topicId': topic, 'postNumber': number, 'excerpt': excerpt},
    })
    assert response.status_code == 200
    post_number = response.json()['postNumber']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET quote_source_version=NULL WHERE topic_id=102 AND post_number=?', (post_number,))
    quote = next(post for post in client.get('/api/v1/discussions/102').json()['posts']
                 if post['postNumber'] == post_number)['quoteRef']
    assert quote['state'] == 'visible' and quote['sourceUnverified'] is True
    assert quote['excerpt'] is None
    page = client.get('/discussions/102').text
    assert '原引用版本无法核对，请查看原楼' in page and excerpt not in page
    assert f'/discussions/{topic}?postNumber={number}#post-{number}' in page
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT quote_excerpt FROM posts WHERE topic_id=102 AND post_number=?', (post_number,)).fetchone()[0] == excerpt
