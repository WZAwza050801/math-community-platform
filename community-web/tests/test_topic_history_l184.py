import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'history-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json()['token']}


def returned_revision(client):
    author = login(client, 'lin.an@campus.example')
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '作者历史',
        'sourceMarkdown': '旧稿 <script>PRIVATE_OLD</script>', 'intentId': 'history-original',
    }).json()
    topic_id = created['topicId']
    staff = login(client, 's1@campus.example')
    result = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'return', 'reason': '补充假设', 'expectedVersion': 1, 'intentId': 'history-return',
    })
    assert result.status_code == 200
    result = client.post(f'/api/v1/discussions/{topic_id}/revisions', headers=author, json={
        'sourceMarkdown': '补充假设的新稿', 'expectedVersion': result.json()['version'], 'intentId': 'history-revise',
    })
    assert result.status_code == 200
    return topic_id, author, staff


def test_author_sees_own_returned_history_not_other_users(client):
    topic_id, author, staff = returned_revision(client)
    url = f'/api/v1/me/topics/{topic_id}/history'
    response = client.get(url, headers=author)
    assert response.status_code == 200
    assert 'no-store' in response.headers['cache-control']
    assert response.json()['current']['sourceMarkdown'] == '补充假设的新稿'
    assert response.json()['items'][0]['sourceMarkdown'] == '旧稿 <script>PRIVATE_OLD</script>'
    assert client.get(url, headers=staff).status_code == 404
    other = login(client, 'qiao.bei@outside.example')
    assert client.get(url, headers=other).status_code == 404
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert client.get(f'/api/v1/discussions/{topic_id}').status_code == 404


@pytest.mark.parametrize('damage', ['topic_withdrawn', 'topic_hidden', 'post_withdrawn', 'community_hidden'])
def test_history_obeys_current_content_availability(client, damage):
    topic_id, author, _ = returned_revision(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        if damage == 'topic_withdrawn':
            db.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (topic_id,))
        elif damage == 'topic_hidden':
            db.execute("UPDATE topics SET visibility='private' WHERE id=?", (topic_id,))
        elif damage == 'post_withdrawn':
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=1", (topic_id,))
        else:
            db.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=?)", (topic_id,))
    response = client.get(f'/api/v1/me/topics/{topic_id}/history', headers=author)
    assert response.status_code == 404
    assert 'PRIVATE_OLD' not in response.text


def test_website_escapes_source_and_rechecks_private_session(client):
    topic_id, _, _ = returned_revision(client)
    login(client, 'lin.an@campus.example')
    mine = client.get('/account/posts')
    assert f'/account/topics/{topic_id}/history' in mine.text
    page = client.get(f'/account/topics/{topic_id}/history')
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'data-private-owner=' in page.text and 'private-page-session.js' in page.text
    assert '&lt;script&gt;PRIVATE_OLD&lt;/script&gt;' in page.text
    assert '<script>PRIVATE_OLD</script>' not in page.text
    login(client, 'qiao.bei@outside.example')
    assert client.get(f'/account/topics/{topic_id}/history').status_code == 404


def test_old_server_template_has_no_history_link(client, monkeypatch):
    import site_app.writes as writes
    topic_id, _, _ = returned_revision(client)
    login(client, 'lin.an@campus.example')
    original = writes._html
    def old_server(request, name, context, status=200):
        context.pop('topicHistorySupported', None)
        return original(request, name, context, status=status)
    monkeypatch.setattr(writes, '_html', old_server)
    assert f'/account/topics/{topic_id}/history' not in client.get('/account/posts').text


def test_history_paginates_without_repeating_or_dropping_snapshots(client):
    topic_id, author, _ = returned_revision(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post_id = db.execute('SELECT id FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()[0]
        author_id = db.execute('SELECT author_id FROM posts WHERE id=?', (post_id,)).fetchone()[0]
        db.executemany('INSERT INTO topic_author_revisions(post_id,topic_id,author_id,source_markdown,version,created_at) VALUES (?,?,?,?,?,?)',
                       [(post_id, topic_id, author_id, f'旧版本 {index}', index + 20, '2026-01-01') for index in range(55)])
    url = f'/api/v1/me/topics/{topic_id}/history'
    first = client.get(url, headers=author).json()
    assert len(first['items']) == 50 and first['nextBefore']
    second = client.get(url, headers=author, params={'before': first['nextBefore']}).json()
    assert len(second['items']) == 6 and second['nextBefore'] is None
    ids = [item['snapshotId'] for item in first['items'] + second['items']]
    assert len(set(ids)) == 56
    assert client.get(url, headers=author, params={'before': 'invalid'}).status_code == 422


def test_legacy_versions_with_unknown_authorship_are_not_shown(client):
    topic_id, author, _ = returned_revision(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        post_id = db.execute('SELECT id FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()[0]
        db.execute("INSERT INTO post_versions(post_id,source_markdown,version,created_at) VALUES (?, 'UNATTRIBUTED-PRIVATE', 999, '2026-01-01')", (post_id,))
    response = client.get(f'/api/v1/me/topics/{topic_id}/history', headers=author)
    assert response.status_code == 200
    assert 'UNATTRIBUTED-PRIVATE' not in response.text


def test_snapshot_owner_is_checked_and_deleting_post_cascades(client):
    topic_id, author, staff = returned_revision(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('PRAGMA foreign_keys=ON')
        post_id = db.execute('SELECT id FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()[0]
        other_id = db.execute("SELECT forum_user_id FROM users WHERE email='s1@campus.example'").fetchone()[0]
        db.execute('INSERT INTO topic_author_revisions(post_id,topic_id,author_id,source_markdown,version,created_at) '
                   "VALUES (?,?,?,'WRONG-AUTHOR-SECRET',99,'2026-01-01')", (post_id, topic_id, other_id))
    response = client.get(f'/api/v1/me/topics/{topic_id}/history', headers=author)
    assert response.status_code == 200 and 'WRONG-AUTHOR-SECRET' not in response.text
    assert client.get(f'/api/v1/me/topics/{topic_id}/history', headers=staff).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('DELETE FROM posts WHERE id=?', (post_id,))
        assert db.execute('SELECT COUNT(*) FROM topic_author_revisions WHERE post_id=?', (post_id,)).fetchone()[0] == 0


def test_published_correction_saves_author_bound_old_version_only_after_approval(client):
    topic_id, author, staff = returned_revision(client)
    status = client.get('/api/v1/me/submissions/revision/history-revise', headers=author).json()
    assert client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'approve', 'reason': '公开讨论', 'expectedVersion': status['version'], 'intentId': 'history-approve',
    }).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        version = db.execute('SELECT version FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()[0]
    pending = client.post(f'/api/v1/discussions/{topic_id}/posts/1/corrections', headers=author, json={
        'sourceMarkdown': '待审更正', 'reason': '补充来源', 'expectedVersion': version, 'intentId': 'history-correct',
    })
    assert pending.status_code == 200 and pending.json()['state'] == 'pending'
    route = f'/api/v1/me/topics/{topic_id}/history'
    assert '待审更正' not in client.get(route, headers=author).text
    approved = client.post(f"/api/v1/staff/corrections/{pending.json()['correctionId']}/decision", headers=staff,
                           json={'action': 'approve', 'reason': '同意', 'intentId': 'history-correct-approve'})
    assert approved.status_code == 200
    history = client.get(route, headers=author).json()
    assert history['current']['sourceMarkdown'] == '待审更正'
    assert [item['sourceMarkdown'] for item in history['items']] == [
        '补充假设的新稿', '旧稿 <script>PRIVATE_OLD</script>']


def test_export_includes_only_currently_authorized_own_history(client):
    topic_id, _, _ = returned_revision(client)
    def export(email):
        login(client, email)
        page = client.get('/account/export')
        fields = {name: re.search(fr'name="{name}" value="([^"]+)"', page.text).group(1)
                  for name in ('csrf', 'handle')}
        return client.post('/account/export', data={**fields, 'password': 'fixture-password'})
    own = export('lin.an@campus.example')
    assert own.status_code == 200
    items = own.json()['scope']['topic_revision_snapshots']
    assert len(items) == 1 and items[0]['topic_id'] == topic_id
    assert 'PRIVATE_OLD' in items[0]['source_markdown']
    assert 'post_history' in own.json()['omitted']  # Unattributed legacy history remains omitted.
    other = export('qiao.bei@outside.example')
    assert other.status_code == 200 and 'PRIVATE_OLD' not in other.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (topic_id,))
    withdrawn = export('lin.an@campus.example')
    assert withdrawn.status_code == 200 and 'PRIVATE_OLD' not in withdrawn.text
