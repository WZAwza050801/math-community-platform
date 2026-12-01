import concurrent.futures
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'withdrawal.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-withdrawal-secret')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE communities SET reply_premod=0 WHERE id='nt'")
            db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='user-u'")
            db.execute("INSERT INTO attachments (id,topic_id,post_number,name,media_type,content,state) "
                       "VALUES ('w607-fixture',102,3,'fixture.png','image/png',X'89504E47','published')")
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def versions(client, post_number=3):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic = db.execute('SELECT version FROM topics WHERE id=102').fetchone()[0]
        post = db.execute('SELECT version FROM posts WHERE topic_id=102 AND post_number=?', (post_number,)).fetchone()[0]
    return topic, post


def test_topic_withdraw_restore_closes_public_read_and_search(client):
    staff = login(client, 's1@campus.example')
    author = login(client, 'lin.an@campus.example')
    topic_version, _ = versions(client)
    endpoint = '/api/v1/staff/discussions/102/actions'
    action = {'action': 'withdraw_topic', 'reason': '隔离治理理由', 'expectedVersion': topic_version,
              'intentId': 'withdraw-topic-e2e-001'}
    assert client.post(endpoint, headers=author, json=action).status_code == 403
    assert client.get('/api/v1/attachments/w607-fixture/content').status_code == 200
    assert '紧性假设是否还能省去' in client.get('/?featured=0').text
    withdrawn = client.post(endpoint, headers=staff, json=action)
    assert withdrawn.status_code == 200 and 'no-store' in withdrawn.headers['cache-control']
    assert client.post(endpoint, headers=staff, json=action).json() == withdrawn.json()
    own = client.get('/api/v1/me/moderation-actions', headers=author)
    assert own.headers['cache-control'] == 'private, no-store' and '隔离治理理由' in own.text
    other = login(client, 'qiao.bei@outside.example')
    assert '隔离治理理由' not in client.get('/api/v1/me/moderation-actions', headers=other).text
    assert client.get('/api/v1/discussions/102').status_code == 404
    assert client.get('/api/v1/attachments/w607-fixture/content').status_code == 404
    retained = client.get('/staff/discussions/102/retained-post?postNumber=3', headers=staff)
    assert retained.status_code == 200 and '查看保留附件' in retained.text
    denied = client.get('/staff/discussions/102/retained-post?postNumber=3', headers=author)
    assert denied.status_code == 403 and 'no-store' in denied.headers['cache-control']
    assert client.get('/staff/discussions/102/posts/3/attachments/w607-fixture', headers=staff).status_code == 200
    assert '紧性假设是否还能省去' not in client.get('/').text
    assert '紧性假设是否还能省去' not in client.get('/api/v1/search', params={'q': '紧性假设', 'scope': 'discussion'}).text
    assert '隔离治理理由' not in client.get('/').text
    restore = {'action': 'restore_topic', 'reason': '复核后恢复', 'expectedVersion': withdrawn.json()['version'],
               'intentId': 'restore-topic-e2e-001'}
    restored = client.post(endpoint, headers=staff, json=restore)
    assert restored.status_code == 200 and client.get('/api/v1/discussions/102').status_code == 200
    assert client.get('/api/v1/attachments/w607-fixture/content').status_code == 200
    assert '紧性假设是否还能省去' in client.get('/api/v1/search', params={'q': '紧性假设', 'scope': 'discussion'}).text


def test_floor_withdraw_filters_attachment_and_restore_requires_own_record(client):
    staff = login(client, 's1@campus.example')
    nonstaff = login(client, 'qiao.bei@outside.example')
    endpoint = '/api/v1/staff/discussions/102/posts/3/actions'
    topic_version, post_version = versions(client)
    body = {'action': 'withdraw', 'reason': '单楼治理理由', 'expectedVersion': topic_version,
            'expectedPostVersion': post_version, 'intentId': 'withdraw-floor-e2e-001'}
    result = client.post(endpoint, headers=staff, json=body)
    assert result.status_code == 200
    assert client.post(endpoint, headers=staff, json=body).json() == result.json()
    assert client.get('/api/v1/attachments/w607-fixture/content').status_code == 404
    staff_attachment = '/staff/discussions/102/posts/3/attachments/w607-fixture'
    protected = client.get(staff_attachment, headers=staff)
    assert protected.status_code == 200 and 'no-store' in protected.headers['cache-control']
    assert client.get(staff_attachment, headers=nonstaff).status_code == 403
    assert '查看保留附件' in client.get('/staff/discussions/102', headers=staff).text
    target = client.get('/api/v1/discussions/102?postNumber=3').json()
    assert target['targetState'] == 'withdrawn' and '单楼治理理由' not in str(target)
    restore = {'action': 'restore', 'reason': '单楼复核恢复', 'expectedVersion': result.json()['version'],
               'expectedPostVersion': result.json()['postVersion'], 'intentId': 'restore-floor-e2e-001'}
    assert client.post(endpoint, headers=staff, json=restore).status_code == 200
    assert client.get('/api/v1/attachments/w607-fixture/content').status_code == 200
    assert client.get(staff_attachment, headers=staff).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute('SELECT version,source_markdown FROM post_versions WHERE post_id=(SELECT id FROM posts WHERE topic_id=102 AND post_number=3) ORDER BY version').fetchall()
        assert [row[0] for row in rows] == [post_version, post_version + 1] and rows[0][1] == rows[1][1]
    version, post_version = versions(client, 11)
    denied = client.post('/api/v1/staff/discussions/102/posts/11/actions', headers=staff, json={
        'action': 'restore', 'reason': '历史状态不能猜测', 'expectedVersion': version,
        'expectedPostVersion': post_version, 'intentId': 'unknown-withdrawal-001'})
    assert denied.status_code == 409


def test_withdrawal_revokes_replyview_unlock(client):
    staff = login(client, 's1@campus.example')
    reader = login(client, 'wei.wei@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                   "VALUES (987001,102,50,'user-a','[replyview]权限回收秘密[/replyview]','published','2026-11-20T00:00:00Z',1)")
        db.execute("INSERT INTO attachments (id,topic_id,post_number,name,media_type,content,state) "
                   "VALUES ('w607-restricted',102,50,'fixture.png','image/png',X'89504E47','published')")
    assert client.get('/api/v1/attachments/w607-restricted/content', headers=reader).status_code == 404
    reply = client.post('/api/v1/discussions/102/replies', headers=reader, json={
        'sourceMarkdown': '我的公开回复', 'intentId': 'unlock-before-removal-001'}).json()
    assert reply['state'] == 'published'
    assert '权限回收秘密' in client.get('/api/v1/discussions/102?postNumber=50', headers=reader).text
    assert client.get('/api/v1/attachments/w607-restricted/content', headers=reader).status_code == 200
    topic_version, post_version = versions(client, reply['postNumber'])
    result = client.post(f"/api/v1/staff/discussions/102/posts/{reply['postNumber']}/actions", headers=staff, json={
        'action': 'withdraw', 'reason': '撤回公开回复', 'expectedVersion': topic_version,
        'expectedPostVersion': post_version, 'intentId': 'withdraw-unlocker-001'})
    assert result.status_code == 200
    assert '权限回收秘密' not in client.get('/api/v1/discussions/102?postNumber=50', headers=reader).text
    assert client.get('/api/v1/attachments/w607-restricted/content', headers=reader).status_code == 404


def test_concurrent_reply_and_topic_withdraw_are_serialized(client):
    staff = login(client, 's1@campus.example')
    author = login(client, 'lin.an@campus.example')
    topic_version, _ = versions(client)
    barrier = threading.Barrier(2)
    def withdraw():
        barrier.wait()
        return client.post('/api/v1/staff/discussions/102/actions', headers=staff, json={
            'action': 'withdraw_topic', 'reason': '并发测试', 'expectedVersion': topic_version,
            'intentId': 'concurrent-withdraw-001'})
    def reply():
        barrier.wait()
        return client.post('/api/v1/discussions/102/replies', headers=author, json={
            'sourceMarkdown': '并发回复', 'intentId': 'withdraw-race-reply-001'})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        left, right = pool.submit(withdraw), pool.submit(reply)
        assert (left.result().status_code, right.result().status_code) in {(200, 404), (409, 200)}


def test_withdrawal_reason_is_bound_to_author_at_action_time(client):
    staff = login(client, 's1@campus.example')
    original = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    topic_version, post_version = versions(client)
    response = client.post('/api/v1/staff/discussions/102/posts/3/actions', headers=staff, json={
        'action': 'withdraw', 'reason': '原作者私有理由', 'expectedVersion': topic_version,
        'expectedPostVersion': post_version, 'intentId': 'reason-author-snapshot-001'})
    assert response.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET author_id='user-b' WHERE topic_id=102 AND post_number=3")
    assert '原作者私有理由' in client.get('/api/v1/me/moderation-actions', headers=original).text
    assert '原作者私有理由' not in client.get('/api/v1/me/moderation-actions', headers=other).text
    assert client.post('/api/v1/staff/discussions/102/posts/3/actions', headers=staff, json={
        'action': 'restore', 'reason': '作者不一致', 'expectedVersion': response.json()['version'],
        'expectedPostVersion': response.json()['postVersion'], 'intentId': 'changed-author-restore-001'}).status_code == 409


def test_withdrawal_does_not_guess_inconsistent_aggregate_counts(client):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE topics SET reply_count=999,like_count=999 WHERE id=102')
        db.execute("INSERT INTO likes (user_id,topic_id,post_number) VALUES ('user-b',102,3)")
    topic_version, post_version = versions(client)
    result = client.post('/api/v1/staff/discussions/102/posts/3/actions', headers=staff, json={
        'action': 'withdraw', 'reason': '核对不一致统计', 'expectedVersion': topic_version,
        'expectedPostVersion': post_version, 'intentId': 'withdraw-unknown-stats-001'})
    assert result.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT reply_count,like_count FROM topics WHERE id=102').fetchone() == (None, None)


def test_floor_withdrawal_rechecks_archive_evidence_and_notifies_editor(client):
    staff = login(client, 's1@campus.example')
    archivist = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成原楼', 'sourceHref': '/discussions/102#post-3', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=archivist, json={
        **base, 'eventType': 'independent_review', 'intentId': 'withdraw-evidence-001'}).json()['eventId']
    result = client.post('/api/v1/staff/problems/Q-A/events', headers=archivist, json={
        **base, 'eventType': 'overall_verification', 'affectsOverall': True, 'basisEventIds': [evidence],
        'intentId': 'withdraw-evidence-decision-001'})
    assert result.json()['overallStatus'] == 'verified'
    topic_version, post_version = versions(client)
    body = {'action': 'withdraw', 'reason': '证据楼层撤下', 'expectedVersion': topic_version,
            'expectedPostVersion': post_version, 'intentId': 'withdraw-evidence-floor-001'}
    endpoint = '/api/v1/staff/discussions/102/posts/3/actions'
    withdrawn = client.post(endpoint, headers=staff, json=body)
    assert withdrawn.status_code == 200
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'
    before = client.get('/api/v1/me/notifications', headers=archivist).json()['items']
    assert any('Q-A 的总体核验依据' in item['body'] for item in before)
    assert client.post(endpoint, headers=staff, json=body).json() == withdrawn.json()
    assert client.get('/api/v1/me/notifications', headers=archivist).json()['items'] == before
    restored = client.post(endpoint, headers=staff, json={'action': 'restore', 'reason': '证据楼层恢复',
                           'expectedVersion': withdrawn.json()['version'], 'expectedPostVersion': withdrawn.json()['postVersion'],
                           'intentId': 'restore-evidence-floor-001'})
    assert restored.status_code == 200
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'
    after = client.get('/api/v1/me/notifications', headers=archivist).json()['items']
    assert any('Q-A 的证据来源状态发生变化' in item['body'] for item in after)


def test_quote_closes_on_withdrawal_and_needs_version_recheck_on_restore(client):
    staff = login(client, 's1@campus.example')
    author = login(client, 'lin.an@campus.example')
    reply = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '引用验收', 'quoteRef': {'topicId': 102, 'postNumber': 3},
        'intentId': 'quote-before-withdrawal-001'}).json()
    number = reply['postNumber']
    def quoted():
        data = client.get(f'/api/v1/discussions/102?postNumber={number}').json()
        return next(post for post in data['posts'] if post['postNumber'] == number)['quoteRef']
    assert quoted()['state'] == 'visible' and quoted()['excerpt']
    topic_version, post_version = versions(client)
    endpoint = '/api/v1/staff/discussions/102/posts/3/actions'
    body = {'action': 'withdraw', 'reason': '引用来源撤下', 'expectedVersion': topic_version,
            'expectedPostVersion': post_version, 'intentId': 'withdraw-quoted-floor-001'}
    withdrawn = client.post(endpoint, headers=staff, json=body).json()
    assert quoted()['state'] == 'withdrawn' and quoted()['excerpt'] is None
    assert client.post('/api/v1/staff/discussions/102/posts/2/actions', headers=staff, json=body).status_code == 409
    assert client.post(endpoint, headers=staff, json={'action': 'restore', 'reason': '引用来源恢复',
                       'expectedVersion': withdrawn['version'], 'expectedPostVersion': withdrawn['postVersion'],
                       'intentId': 'restore-quoted-floor-001'}).status_code == 200
    assert quoted()['sourceChanged'] and quoted()['excerpt'] is None


def test_incompatible_floor_audit_table_preserves_existing_data(tmp_path):
    from site_app.db import SCHEMA, connect, init_db
    path = tmp_path / 'floor-audit-conflict.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.execute('CREATE TABLE floor_moderation_actions (id INTEGER PRIMARY KEY, note TEXT)')
        db.execute("INSERT INTO floor_moderation_actions(note) VALUES ('keep')")
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(path)
    with connect(path) as db:
        assert db.execute('SELECT note FROM floor_moderation_actions').fetchone()['note'] == 'keep'
        assert 'reply_locked_at' not in {row['name'] for row in db.execute('PRAGMA table_info(topics)')}


def test_unknown_withdrawal_and_first_floor_cannot_be_restored_or_changed(client):
    staff = login(client, 's1@campus.example')
    topic_version, _ = versions(client)
    assert client.post('/api/v1/staff/discussions/102/posts/1/actions', headers=staff, json={
        'action': 'withdraw', 'reason': '首楼', 'expectedVersion': topic_version,
        'expectedPostVersion': 1, 'intentId': 'first-floor-denied-001'}).status_code == 422
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=102")
    assert client.post('/api/v1/staff/discussions/102/actions', headers=staff, json={
        'action': 'restore_topic', 'reason': '无法确认历史来源', 'expectedVersion': topic_version,
        'intentId': 'unknown-topic-restore-001'}).status_code == 409
    client.cookies.clear()
    denied = client.get('/api/v1/me/moderation-actions')
    assert denied.status_code == 401 and 'no-store' in denied.headers['cache-control']


def test_floor_write_rolls_back_if_archive_update_fails(client, monkeypatch):
    import site_app.writes as writes
    staff = login(client, 's1@campus.example')
    topic_version, post_version = versions(client)
    def fail_update(*args):
        raise RuntimeError('simulated archive failure')
    monkeypatch.setattr(writes, '_notify_archive_source_states', fail_update)
    with pytest.raises(RuntimeError, match='simulated archive failure'):
        client.post('/api/v1/staff/discussions/102/posts/3/actions', headers=staff, json={
            'action': 'withdraw', 'reason': '原子性测试', 'expectedVersion': topic_version,
            'expectedPostVersion': post_version, 'intentId': 'floor-atomic-rollback-001'})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state,version FROM posts WHERE topic_id=102 AND post_number=3').fetchone() == ('published', post_version)
        assert db.execute('SELECT version FROM topics WHERE id=102').fetchone()[0] == topic_version
        assert db.execute('SELECT COUNT(*) FROM floor_moderation_actions').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM post_versions WHERE post_id=(SELECT id FROM posts WHERE topic_id=102 AND post_number=3)').fetchone()[0] == 0


def test_topic_withdraw_rolls_back_if_search_sync_fails(client, monkeypatch):
    import site_app.writes as writes
    staff = login(client, 's1@campus.example')
    topic_version, _ = versions(client)
    def fail_sync(*args):
        raise RuntimeError('simulated search failure')
    monkeypatch.setattr(writes, 'reindex_topic', fail_sync)
    with pytest.raises(RuntimeError, match='simulated search failure'):
        client.post('/api/v1/staff/discussions/102/actions', headers=staff, json={
            'action': 'withdraw_topic', 'reason': '原子性测试', 'expectedVersion': topic_version,
            'intentId': 'topic-atomic-rollback-001'})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state,version FROM topics WHERE id=102').fetchone() == ('published', topic_version)
        assert db.execute("SELECT COUNT(*) FROM topic_moderation_actions WHERE action='withdraw_topic'").fetchone()[0] == 0


def test_topic_restore_rechecks_unchanged_archive_source(client):
    staff = login(client, 's1@campus.example')
    archivist = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成原楼', 'sourceHref': '/discussions/102#post-3', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=archivist, json={
        **base, 'eventType': 'independent_review', 'intentId': 'topic-withdraw-evidence-001'}).json()['eventId']
    result = client.post('/api/v1/staff/problems/Q-A/events', headers=archivist, json={
        **base, 'eventType': 'overall_verification', 'affectsOverall': True, 'basisEventIds': [evidence],
        'intentId': 'topic-withdraw-decision-001'})
    assert result.json()['overallStatus'] == 'verified'
    topic_version, _ = versions(client)
    endpoint = '/api/v1/staff/discussions/102/actions'
    withdrawn = client.post(endpoint, headers=staff, json={'action': 'withdraw_topic', 'reason': '证据主题撤下',
                            'expectedVersion': topic_version, 'intentId': 'evidence-topic-withdraw-001'}).json()
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'
    restored = client.post(endpoint, headers=staff, json={'action': 'restore_topic', 'reason': '证据主题恢复',
                           'expectedVersion': withdrawn['version'], 'intentId': 'evidence-topic-restore-001'})
    assert restored.status_code == 200
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'


@pytest.mark.parametrize('target', ['floor-source', 'floor-attachment', 'topic-child'])
def test_restore_refuses_changed_retained_content(client, target):
    staff = login(client, 's1@campus.example')
    topic_version, post_version = versions(client)
    if target == 'topic-child':
        endpoint = '/api/v1/staff/discussions/102/actions'
        result = client.post(endpoint, headers=staff, json={
            'action': 'withdraw_topic', 'reason': '内容快照检查', 'expectedVersion': topic_version,
            'intentId': 'snapshot-topic-withdraw-001'}).json()
        restore = {'action': 'restore_topic', 'reason': '尝试恢复', 'expectedVersion': result['version'],
                   'intentId': 'snapshot-topic-restore-001'}
    else:
        endpoint = '/api/v1/staff/discussions/102/posts/3/actions'
        result = client.post(endpoint, headers=staff, json={
            'action': 'withdraw', 'reason': '内容快照检查', 'expectedVersion': topic_version,
            'expectedPostVersion': post_version, 'intentId': 'snapshot-floor-withdraw-001'}).json()
        restore = {'action': 'restore', 'reason': '尝试恢复', 'expectedVersion': result['version'],
                   'expectedPostVersion': result['postVersion'], 'intentId': 'snapshot-floor-restore-001'}
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if target == 'floor-attachment':
            db.execute("UPDATE attachments SET name='changed.png' WHERE id='w607-fixture'")
        else:
            db.execute("UPDATE posts SET source_markdown='后台发生的未登记变化' WHERE topic_id=102 AND post_number=3")
    assert client.post(endpoint, headers=staff, json=restore).status_code == 409
    assert client.get('/api/v1/attachments/w607-fixture/content').status_code == 404
