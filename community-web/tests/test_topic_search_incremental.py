import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect, reindex
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'incremental.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-incremental-search')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def index_snapshot(path):
    with sqlite3.connect(path) as db:
        return (db.execute('SELECT * FROM search_doc ORDER BY doc_key').fetchall(),
                db.execute('SELECT doc_key,title,body FROM search_fts ORDER BY doc_key').fetchall())


def assert_matches_full_rebuild(path):
    actual = index_snapshot(path)
    with connect(path) as db:
        reindex(db)
    assert index_snapshot(path) == actual


def search_ids(client, query):
    response = client.get('/api/v1/search', params={'q': query, 'scope': 'discussion'})
    assert response.status_code == 200
    return {item['id'] for item in response.json()['items']}


def test_topic_publication_correction_and_moderation_match_full_rebuild(client, monkeypatch):
    from site_app import writes
    monkeypatch.setattr(writes, 'reindex', lambda conn: pytest.fail('topic write rebuilt the full index'))
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        db.execute("UPDATE communities SET topic_premod=0 WHERE id='nt'")
    payload = {'communityId': 'number-theory', 'title': '增量搜索主题',
               'sourceMarkdown': '初始公开字词 [replyview]隐藏秘密字词[/replyview]', 'intentId': 'incremental-topic-01'}
    created = client.post('/api/v1/discussions', headers=author, json=payload)
    assert created.status_code == 200 and created.json()['state'] == 'published'
    topic = created.json()['topicId']
    assert client.post('/api/v1/discussions', headers=author, json=payload).json() == created.json()
    assert_matches_full_rebuild(path)
    assert '隐藏秘密字词' not in str(index_snapshot(path))

    corrected = client.post(f'/api/v1/discussions/{topic}/posts/1/corrections', headers=author, json={
        'sourceMarkdown': '更正公开字词 [replyview]另一隐藏字词[/replyview]', 'reason': '更正',
        'expectedVersion': 1, 'intentId': 'incremental-correction-01'})
    assert corrected.status_code == 200 and corrected.json()['state'] == 'published'
    assert str(topic) in search_ids(client, '更正公开字词')
    assert str(topic) not in search_ids(client, '初始公开字词')
    assert '另一隐藏字词' not in str(index_snapshot(path))
    assert_matches_full_rebuild(path)

    endpoint = f'/api/v1/staff/discussions/{topic}/actions'
    withdrawn = client.post(endpoint, headers=staff, json={'action': 'withdraw_topic', 'reason': '治理',
        'expectedVersion': 1, 'intentId': 'incremental-withdraw-01'})
    assert withdrawn.status_code == 200
    assert str(topic) not in search_ids(client, '更正公开字词')
    assert_matches_full_rebuild(path)
    restored = client.post(endpoint, headers=staff, json={'action': 'restore_topic', 'reason': '恢复',
        'expectedVersion': withdrawn.json()['version'], 'intentId': 'incremental-restore-01'})
    assert restored.status_code == 200
    assert str(topic) in search_ids(client, '更正公开字词')
    assert_matches_full_rebuild(path)

    with sqlite3.connect(path) as db:
        db.execute("UPDATE communities SET topic_premod=1 WHERE id='nt'")
    pending = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '审核搜索主题', 'sourceMarkdown': '待审公开字词',
        'intentId': 'incremental-pending-01'})
    assert pending.status_code == 200 and pending.json()['state'] == 'pending'
    assert '待审公开字词' not in str(index_snapshot(path))
    decision = client.post(f"/api/v1/staff/topics/{pending.json()['topicId']}/decision", headers=staff, json={
        'action': 'approve', 'expectedVersion': 1, 'intentId': 'incremental-approve-01'})
    assert decision.status_code == 200
    assert str(pending.json()['topicId']) in search_ids(client, '待审公开字词')
    assert_matches_full_rebuild(path)


def test_index_failure_rolls_back_new_topic(client, monkeypatch):
    from site_app import writes
    author = login(client, 'lin.an@campus.example')
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        db.execute("UPDATE communities SET topic_premod=0 WHERE id='nt'")
    before = index_snapshot(path)
    original = writes.reindex_topic

    def fail_after_index(conn, topic_id):
        original(conn, topic_id)
        raise RuntimeError('synthetic index failure')

    monkeypatch.setattr(writes, 'reindex_topic', fail_after_index)
    with pytest.raises(RuntimeError, match='synthetic index failure'):
        client.post('/api/v1/discussions', headers=author, json={'communityId': 'number-theory',
            'title': '不可残留', 'sourceMarkdown': '不应发表', 'intentId': 'incremental-rollback-01'})
    assert index_snapshot(path) == before
    with sqlite3.connect(path) as db:
        assert not db.execute("SELECT 1 FROM topics WHERE title='不可残留'").fetchone()
