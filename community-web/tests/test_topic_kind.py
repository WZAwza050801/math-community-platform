import sqlite3
import re

import pytest
from fastapi.testclient import TestClient

from site_app.db import init_db
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as result:
        yield result


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json()['token']}


def test_topic_kind_capability_is_explicit_and_not_cached(client):
    response = client.get('/api/v1/capabilities')
    assert response.status_code == 200
    assert response.json()['topicKind'] is True
    assert 'no-store' in response.headers['cache-control']


@pytest.mark.parametrize('kind', ['discussion', 'proof_attempt', 'new_question'])
def test_kind_survives_review_and_appears_only_when_public(client, kind):
    author = login(client, 'lin.an@campus.example')
    payload = {'communityId': 'number-theory', 'title': '合成主题', 'sourceMarkdown': '合成正文',
               'topicKind': kind, 'intentId': 'topic-kind-' + kind}
    first = client.post('/api/v1/discussions', headers=author, json=payload)
    assert first.status_code == 200
    topic_id = first.json()['topicId']
    assert first.json()['topicKind'] == kind
    status = client.get('/api/v1/me/submissions/topic/' + payload['intentId'], headers=author).json()
    assert status['topicKind'] == kind
    retry = client.post('/api/v1/discussions', headers=author, json=payload)
    assert retry.json()['topicId'] == topic_id
    changed = client.post('/api/v1/discussions', headers=author,
                          json={**payload, 'topicKind': 'proof_attempt' if kind != 'proof_attempt' else 'discussion'})
    assert changed.status_code == 409
    assert client.get(f'/api/v1/discussions/{topic_id}').status_code == 404
    mine = client.get('/api/v1/me/posts', headers=author).json()['topics']
    assert next(item for item in mine if item['topicId'] == topic_id)['topicKind'] == kind
    staff = login(client, 's1@campus.example')
    reviewed = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff,
                           json={'action': 'approve', 'reason': '合成审核', 'expectedVersion': 1,
                                 'intentId': 'approve-kind-' + kind})
    assert reviewed.status_code == 200
    assert client.get(f'/api/v1/discussions/{topic_id}').json()['topic']['topicKind'] == kind
    listing = client.get('/api/v1/communities/number-theory?sort=new').json()
    assert next(item for item in listing['items'] if item['id'] == topic_id)['topicKind'] == kind
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'


def test_legacy_and_invalid_topic_kinds(client):
    author = login(client, 'lin.an@campus.example')
    base = {'communityId': 'number-theory', 'title': '旧版主题', 'sourceMarkdown': '合成正文'}
    created = client.post('/api/v1/discussions', headers=author, json={**base, 'intentId': 'legacy-kind'})
    assert created.status_code == 200
    item = next(row for row in client.get('/api/v1/me/posts', headers=author).json()['topics']
                if row['topicId'] == created.json()['topicId'])
    assert item['topicKind'] is None
    assert client.get('/api/v1/discussions/102').json()['topic']['topicKind'] is None
    for index, value in enumerate(['proof', '', 1, False, [], {}]):
        invalid = client.post('/api/v1/discussions', headers=author,
                              json={**base, 'topicKind': value, 'intentId': f'invalid-kind-{index}'})
        assert invalid.status_code == 422


def test_migration_preserves_old_topics_without_inventing_kind(tmp_path):
    path = tmp_path / 'old.sqlite'
    init_db(path)
    with sqlite3.connect(path) as conn:
        columns = {row[1] for row in conn.execute('PRAGMA table_info(topics)')}
        if 'topic_kind' in columns:
            conn.execute('ALTER TABLE topics DROP COLUMN topic_kind')
        conn.execute("INSERT INTO topics (id, community_id, title, author_id, state, visibility, views_known, version) "
                     "VALUES (42, 'old', '旧主题', 'old-user', 'pending', 'public', 0, 1)")
    init_db(path)
    init_db(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT title, topic_kind FROM topics WHERE id = 42').fetchone() == ('旧主题', None)


def test_website_can_choose_and_display_topic_kind_without_losing_failed_draft(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/communities/number-theory/compose')
    assert 'name="topicKind"' in page.text
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    base = {'title': '分类测试问题', 'problemUid': '', 'topicKind': 'new_question',
            'writeCsrf': csrf, 'intentId': 'html-topic-kind'}
    failed = client.post('/communities/number-theory/compose', data={**base, 'sourceMarkdown': ''})
    assert failed.status_code == 422
    assert re.search(r'<option value="new_question"\s+selected', failed.text)
    assert '分类测试问题' in failed.text
    created = client.post('/communities/number-theory/compose', data={**base, 'sourceMarkdown': '问题的合成陈述。'},
                          follow_redirects=False)
    assert created.status_code == 303
    confirmation = client.get(created.headers['location'])
    assert '主题已提交' in confirmation.text
    assert '证明已提交' not in confirmation.text
    mine = client.get('/api/v1/me/posts').json()['topics']
    item = next(row for row in mine if row['title'] == '分类测试问题')
    assert item['topicKind'] == 'new_question'
    assert '新问题' in client.get('/account/posts').text
    assert client.get(f"/discussions/{item['topicId']}").status_code == 404
    staff = login(client, 's1@campus.example')
    assert client.post(f"/api/v1/staff/topics/{item['topicId']}/decision", headers=staff,
                       json={'action': 'approve', 'reason': '合成审核', 'expectedVersion': 1,
                             'intentId': 'approve-html-topic-kind'}).status_code == 200
    assert '新问题' in client.get(f"/discussions/{item['topicId']}").text
    assert '新问题' in client.get('/communities/number-theory?sort=new').text


def test_website_hides_kind_picker_when_older_server_cannot_save_it(client, monkeypatch):
    import site_app.writes as writes

    original = writes._html

    def old_process(request, name, context, status=200):
        context.pop('topicKindSupported', None)
        return original(request, name, context, status=status)

    monkeypatch.setattr(writes, '_html', old_process)
    page = client.get('/communities/number-theory/compose')
    assert 'name="topicKind"' not in page.text
    assert '当前服务尚未加载主题类型功能' in page.text


def test_staff_topic_decision_api_requires_csrf_for_cookie_session(client):
    author = login(client, 'lin.an@campus.example')
    topic = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '审核校验', 'sourceMarkdown': '合成正文',
        'intentId': 'csrf-staff-topic-01',
    }).json()['topicId']
    assert client.post('/login', data={'email': 's1@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/staff/topics')
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    body = {'action': 'approve', 'expectedVersion': 1, 'intentId': 'csrf-staff-decision-01'}
    assert client.post(f'/api/v1/staff/topics/{topic}/decision', json=body).status_code == 403
    assert client.get(f'/api/v1/discussions/{topic}').status_code == 404
    assert client.post(f'/api/v1/staff/topics/{topic}/decision', json=body,
                       headers={'X-CSRF-Token': csrf}).status_code == 200


@pytest.mark.parametrize('missing_capability', ['reviewDetailsSupported', 'reviewIntegritySupported'])
def test_staff_page_warns_if_old_process_cannot_safely_review(client, monkeypatch, missing_capability):
    import site_app.writes as writes

    staff = login(client, 's1@campus.example')
    original = writes._html

    def old_process(request, name, context, status=200):
        if name == 'staff.html':
            context.pop(missing_capability, None)
        return original(request, name, context, status=status)

    monkeypatch.setattr(writes, '_html', old_process)
    page = client.get('/staff/topics', headers=staff)
    assert '当前服务尚未加载完整审核功能' in page.text
    assert 'name="action"' not in page.text


@pytest.mark.parametrize('damage', ['missing', 'withdrawn', 'wrong_author', 'empty'])
def test_unreviewable_opening_post_cannot_be_approved_or_returned(client, damage):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '异常待审主题', 'sourceMarkdown': '合成正文',
        'intentId': 'damaged-review-topic-01',
    }).json()
    topic_id = created['topicId']
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        if damage == 'missing':
            conn.execute('DELETE FROM posts WHERE topic_id = ? AND post_number = 1', (topic_id,))
        elif damage == 'withdrawn':
            conn.execute("UPDATE posts SET state = 'withdrawn' WHERE topic_id = ? AND post_number = 1", (topic_id,))
        elif damage == 'wrong_author':
            conn.execute("UPDATE posts SET author_id = 'user-s1' WHERE topic_id = ? AND post_number = 1", (topic_id,))
        else:
            conn.execute("UPDATE posts SET source_markdown = ? WHERE topic_id = ? AND post_number = 1", (' \n\u3000', topic_id))
    for action in ('approve', 'return'):
        result = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
            'action': action, 'reason': '核对', 'expectedVersion': created['version'],
            'intentId': f'damaged-review-{action}-01',
        })
        assert result.status_code == 409
    page = client.get('/staff/topics', headers=staff)
    section = re.search(r'<section>\s*<h2>异常待审主题</h2>(.*?)</section>', page.text, re.S).group(1)
    assert '待审正文不可用' in section
    assert 'name="action"' not in section
    assert client.get(f'/api/v1/discussions/{topic_id}').status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute('SELECT state, version FROM topics WHERE id = ?', (topic_id,)).fetchone() == ('pending', 1)
        assert conn.execute("SELECT COUNT(*) FROM intents WHERE action = 'review-topic' AND intent_id LIKE 'damaged-review-%-01'").fetchone()[0] == 0
