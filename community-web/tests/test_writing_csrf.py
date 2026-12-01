import re
import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'writing.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-writing-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return response.json()['token']


def csrf(page):
    assert page.headers['cache-control'] == 'private, no-store'
    return re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)


@pytest.mark.parametrize('kind', ['topic', 'reply'])
def test_form_rejects_missing_or_stale_session_and_preserves_draft(client, kind):
    login(client, 'lin.an@campus.example')
    page_path = '/communities/number-theory/compose' if kind == 'topic' else '/discussions/102/reply?postNumber=3'
    target = '/communities/number-theory/compose' if kind == 'topic' else '/discussions/102/reply'
    data = {'title': '合成测试标题', 'problemUid': 'Q-A', 'sourceMarkdown': '保留的合成草稿 <内容>',
            'postNumber': '3', 'excerpt': '仍需紧性假设', 'intentId': 'csrf-form-' + kind}
    old = csrf(client.get(page_path))
    denied = client.post(target, data=data)
    assert denied.status_code == 403 and '保留的合成草稿 &lt;内容&gt;' in denied.text
    login(client, 'qiao.bei@outside.example')
    denied = client.post(target, data={**data, 'writeCsrf': old})
    assert denied.status_code == 403 and '保留的合成草稿 &lt;内容&gt;' in denied.text
    assert '请核对当前账号后再次提交' in denied.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE source_markdown=?', (data['sourceMarkdown'],)).fetchone()[0] == 0
    new = csrf(denied)
    assert new != old
    response = client.post(target, data={**data, 'writeCsrf': new}, follow_redirects=False)
    assert response.status_code == 303
    repeat = client.post(target, data={**data, 'writeCsrf': new}, follow_redirects=False)
    assert repeat.status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE source_markdown=?', (data['sourceMarkdown'],)).fetchone()[0] == 1


@pytest.mark.parametrize('kind', ['topic', 'reply'])
def test_api_cookie_requires_csrf_and_bearer_remains_compatible(client, kind):
    token = login(client, 'lin.an@campus.example')
    page = client.get('/communities/number-theory/compose')
    valid = csrf(page)
    target = '/api/v1/discussions' if kind == 'topic' else '/api/v1/discussions/102/replies'
    data = {'communityId': 'number-theory', 'title': 'API 合成测试', 'sourceMarkdown': 'API 合成正文',
            'intentId': 'csrf-api-' + kind}
    denied = client.post(target, json=data)
    assert denied.status_code == 403
    assert client.post(target, headers={'X-CSRF-Token': 'wrong'}, json=data).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE source_markdown=?', (data['sourceMarkdown'],)).fetchone()[0] == 0
    accepted = client.post(target, headers={'X-CSRF-Token': valid}, json=data)
    assert accepted.status_code == 200, accepted.text
    again = client.post(target, headers={'Authorization': 'Bearer ' + token}, json=data)
    assert again.status_code == 200 and again.json() == accepted.json()
    assert client.post(target, headers={'Authorization': 'Bearer invalid'}, json=data).status_code == 401


def test_csrf_is_available_without_demo_images_and_does_not_bypass_verification(client):
    login(client, 'wei.wei@campus.example')
    client.app.state.settings = replace(client.app.state.settings, env='production')
    page = client.get('/communities/number-theory/compose')
    value = csrf(page)
    assert 'data-image-csrf="' not in page.text or 'data-image-csrf=""' in page.text
    denied = client.post('/communities/number-theory/compose', data={
        'writeCsrf': value, 'title': '未验证测试', 'sourceMarkdown': '内容', 'intentId': 'unverified-csrf-test'})
    assert denied.status_code == 403 and '验证邮箱后才能发表' in denied.text


def returned_topic(client):
    author = login(client, 'lin.an@campus.example')
    created = client.post('/api/v1/discussions', headers={'Authorization': 'Bearer ' + author}, json={
        'communityId': 'number-theory', 'title': '修订会话测试', 'sourceMarkdown': '原来的合成正文',
        'intentId': 'csrf-revision-topic-01',
    })
    assert created.status_code == 200
    topic = created.json()['topicId']
    staff = login(client, 's1@campus.example')
    returned = client.post(f'/api/v1/staff/topics/{topic}/decision', headers={'Authorization': 'Bearer ' + staff}, json={
        'action': 'return', 'reason': '请补充', 'expectedVersion': 1, 'intentId': 'csrf-revision-return-01',
    })
    assert returned.status_code == 200
    return topic


def test_revision_form_rejects_stale_session_preserves_text_and_retries(client):
    topic = returned_topic(client)
    login(client, 'lin.an@campus.example')
    page = client.get('/account/posts')
    old_csrf = csrf(page)
    data = {'sourceMarkdown': '保留的修订 <内容>', 'expectedVersion': '2', 'intentId': 'csrf-revision-form-01'}
    denied = client.post(f'/discussions/{topic}/revisions', data=data)
    assert denied.status_code == 403 and '保留的修订 &lt;内容&gt;' in denied.text
    assert denied.headers['cache-control'] == 'private, no-store'
    client.post('/logout', follow_redirects=False)
    expired = client.post(f'/discussions/{topic}/revisions', data={**data, 'writeCsrf': old_csrf})
    assert expired.status_code == 401 and '保留的修订 &lt;内容&gt;' in expired.text
    assert expired.headers['cache-control'] == 'private, no-store'
    login(client, 'qiao.bei@outside.example')
    denied = client.post(f'/discussions/{topic}/revisions', data={**data, 'writeCsrf': old_csrf})
    assert denied.status_code == 403 and '保留的修订 &lt;内容&gt;' in denied.text
    assert '请核对当前账号后再次提交' in denied.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state, version FROM topics WHERE id=?', (topic,)).fetchone() == ('needs_revision', 2)
    login(client, 'lin.an@campus.example')
    new_csrf = csrf(client.get('/account/posts'))
    assert new_csrf != old_csrf
    response = client.post(f'/discussions/{topic}/revisions', data={**data, 'writeCsrf': new_csrf}, follow_redirects=False)
    assert response.status_code == 303
    login(client, 'lin.an@campus.example')
    newer_csrf = csrf(client.get('/communities/number-theory/compose'))
    repeat = client.post(f'/discussions/{topic}/revisions', data={**data, 'writeCsrf': newer_csrf}, follow_redirects=False)
    assert repeat.status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state, version FROM topics WHERE id=?', (topic,)).fetchone() == ('pending', 3)
        assert db.execute('SELECT COUNT(*) FROM post_versions WHERE post_id=(SELECT id FROM posts WHERE topic_id=? AND post_number=1)', (topic,)).fetchone()[0] == 1


def test_revision_api_cookie_needs_csrf_and_bearer_retry_is_compatible(client):
    topic = returned_topic(client)
    author = login(client, 'lin.an@campus.example')
    token = csrf(client.get('/communities/number-theory/compose'))
    body = {'sourceMarkdown': 'API 修订正文', 'expectedVersion': 2, 'intentId': 'csrf-revision-api-01'}
    target = f'/api/v1/discussions/{topic}/revisions'
    assert client.post(target, json=body).status_code == 403
    assert client.post(target, headers={'X-CSRF-Token': 'wrong'}, json=body).status_code == 403
    accepted = client.post(target, headers={'X-CSRF-Token': token}, json=body)
    assert accepted.status_code == 200
    retry = client.post(target, headers={'Authorization': 'Bearer ' + author}, json=body)
    assert retry.status_code == 200 and retry.json() == accepted.json()


def test_old_server_hides_revision_form_but_preserves_original_text(client, monkeypatch):
    import site_app.writes as writes

    returned_topic(client)
    login(client, 'lin.an@campus.example')
    original = writes._html

    def old_process(request, name, context, status=200):
        if name == 'posts.html':
            context.pop('revisionCsrfSupported', None)
        return original(request, name, context, status=status)

    monkeypatch.setattr(writes, '_html', old_process)
    page = client.get('/account/posts')
    assert '当前服务尚未加载修订保护' in page.text
    assert '原来的合成正文' in page.text
    assert 'name="sourceMarkdown"' not in page.text


def report_csrf(page):
    assert page.headers['cache-control'] == 'private, no-store'
    return re.search(r'name="reportCsrf" value="([^"]+)"', page.text).group(1)


def test_report_form_rejects_changed_session_and_preserves_private_note(client):
    login(client, 'lin.an@campus.example')
    old_csrf = report_csrf(client.get('/discussions/102?postNumber=2'))
    data = {'postNumber': '2', 'ruleCode': 'abuse', 'note': '合成举报 <私有说明>', 'intentId': 'csrf-report-form-01'}
    missing = client.post('/discussions/102/report', data=data)
    assert missing.status_code == 403 and '合成举报 &lt;私有说明&gt;' in missing.text
    assert 'name="reportCsrf"' not in missing.text
    assert missing.headers['cache-control'] == 'private, no-store'
    client.post('/logout', follow_redirects=False)
    expired = client.post('/discussions/102/report', data={**data, 'reportCsrf': old_csrf})
    assert expired.status_code == 401 and '合成举报 &lt;私有说明&gt;' in expired.text
    login(client, 'qiao.bei@outside.example')
    changed = client.post('/discussions/102/report', data={**data, 'reportCsrf': old_csrf})
    assert changed.status_code == 403 and '合成举报 &lt;私有说明&gt;' in changed.text
    assert '请核对当前账号' in changed.text and '再次提交举报' not in changed.text
    assert '讨论 102 第 2 楼' in changed.text and '辱骂或人身攻击' in changed.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM reports WHERE intent_id=?', (data['intentId'],)).fetchone()[0] == 0
    login(client, 'lin.an@campus.example')
    new_csrf = report_csrf(client.get('/discussions/102?postNumber=2'))
    first = client.post('/discussions/102/report', data={**data, 'reportCsrf': new_csrf}, follow_redirects=False)
    assert first.status_code == 303
    login(client, 'lin.an@campus.example')
    next_csrf = report_csrf(client.get('/discussions/102?postNumber=2'))
    retry = client.post('/discussions/102/report', data={**data, 'reportCsrf': next_csrf}, follow_redirects=False)
    assert retry.status_code == 303 and retry.headers['location'] == first.headers['location']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT reporter_id, COUNT(*) FROM reports WHERE intent_id=?', (data['intentId'],)).fetchone() == ('user-a', 1)


def test_report_api_cookie_needs_csrf_and_bearer_retry_is_compatible(client):
    author = login(client, 'lin.an@campus.example')
    token = csrf(client.get('/communities/number-theory/compose'))
    data = {'topicId': 102, 'postNumber': 2, 'ruleCode': 'spam', 'note': 'API 合成说明', 'intentId': 'csrf-report-api-01'}
    assert client.post('/api/v1/reports', json=data).status_code == 403
    assert client.post('/api/v1/reports', json=data, headers={'X-CSRF-Token': 'bad'}).status_code == 403
    first = client.post('/api/v1/reports', json=data, headers={'X-CSRF-Token': token})
    assert first.status_code == 200
    retry = client.post('/api/v1/reports', json=data, headers={'Authorization': 'Bearer ' + author})
    assert retry.status_code == 200 and retry.json() == first.json()


def test_old_server_hides_report_form(client, monkeypatch):
    import site_app.main as main

    login(client, 'lin.an@campus.example')
    original = main._page

    def old_process(request, name, context):
        if name == 'discussion.html':
            context.pop('reportCsrfSupported', None)
        return original(request, name, context)

    monkeypatch.setattr(main, '_page', old_process)
    page = client.get('/discussions/102?postNumber=2')
    assert '当前服务尚未加载举报保护' in page.text
    assert 'name="reportCsrf"' not in page.text


def block_csrf(page):
    assert page.headers['cache-control'] == 'private, no-store'
    return re.search(r'name="blockCsrf" value="([^"]+)"', page.text).group(1)


def test_block_and_unblock_forms_reject_other_sessions(client):
    qiao = login(client, 'qiao.bei@outside.example')
    old = block_csrf(client.get('/discussions/102?postNumber=1'))
    login(client, 's1@campus.example')
    denied = client.post('/account/blocks', data={'handle': 'lin-an', 'blockCsrf': old})
    assert denied.status_code == 403 and denied.headers['cache-control'] == 'private, no-store'
    assert '会话已变更' in denied.text and '还没有屏蔽任何人' not in denied.text
    assert client.get('/api/v1/me/blocks').json()['items'] == []
    assert client.put('/api/v1/me/blocks/lin-an', headers={'Authorization': 'Bearer ' + qiao}).status_code == 200
    s1 = login(client, 's1@campus.example')
    assert client.put('/api/v1/me/blocks/lin-an', headers={'Authorization': 'Bearer ' + s1}).status_code == 200
    login(client, 'qiao.bei@outside.example')
    old_list = block_csrf(client.get('/account/blocks'))
    login(client, 's1@campus.example')
    denied = client.post('/account/blocks/remove', data={'handle': 'lin-an', 'blockCsrf': old_list})
    assert denied.status_code == 403 and denied.headers['cache-control'] == 'private, no-store'
    assert [x['handle'] for x in client.get('/api/v1/me/blocks').json()['items']] == ['lin-an']
    login(client, 'qiao.bei@outside.example')
    token = block_csrf(client.get('/account/blocks'))
    assert client.post('/account/blocks/remove', data={'handle': 'lin-an', 'blockCsrf': token}, follow_redirects=False).status_code == 303
    assert client.post('/account/blocks/remove', data={'handle': 'lin-an', 'blockCsrf': token}, follow_redirects=False).status_code == 303
    assert client.get('/api/v1/me/blocks').json()['items'] == []


def test_block_api_cookie_needs_csrf_bearer_remains_compatible(client):
    token = login(client, 'qiao.bei@outside.example')
    csrf_token = csrf(client.get('/communities/number-theory/compose'))
    path = '/api/v1/me/blocks/lin-an'
    denied = client.put(path)
    assert denied.status_code == 403 and denied.headers['cache-control'] == 'private, no-store'
    assert client.get('/api/v1/me/blocks').json()['items'] == []
    invalid_bearer = client.put(path, headers={'Authorization': 'Bearer invalid'})
    assert invalid_bearer.status_code == 401 and invalid_bearer.headers['cache-control'] == 'private, no-store'
    blocked = client.put(path, headers={'X-CSRF-Token': csrf_token})
    assert blocked.json()['blocked'] is True and blocked.headers['cache-control'] == 'private, no-store'
    assert client.put(path, headers={'Authorization': 'Bearer ' + token}).json()['blocked'] is True
    assert client.delete(path).status_code == 403
    assert client.delete(path, headers={'X-CSRF-Token': 'bad'}).status_code == 403
    assert client.delete(path, headers={'Authorization': 'Bearer ' + token}).json()['blocked'] is False
    client.post('/logout', follow_redirects=False)
    anonymous = client.get('/api/v1/me/blocks')
    assert anonymous.status_code == 401 and anonymous.headers['cache-control'] == 'private, no-store'


@pytest.mark.parametrize('page_kind', ['discussion', 'blocks'])
def test_old_server_hides_block_forms(client, monkeypatch, page_kind):
    import site_app.main as main
    import site_app.writes as writes

    qiao = login(client, 'qiao.bei@outside.example')
    assert client.put('/api/v1/me/blocks/lin-an', headers={'Authorization': 'Bearer ' + qiao}).status_code == 200
    if page_kind == 'discussion':
        original = main._page
        def old_process(request, name, context):
            context.pop('blockCsrfSupported', None)
            return original(request, name, context)
        monkeypatch.setattr(main, '_page', old_process)
        page = client.get('/discussions/102')
    else:
        original = writes._html
        def old_process(request, name, context, status=200):
            context.pop('blockCsrfSupported', None)
            return original(request, name, context, status=status)
        monkeypatch.setattr(writes, '_html', old_process)
        page = client.get('/account/blocks')
        assert '林安' in page.text
    assert '当前服务尚未加载屏蔽保护' in page.text
    assert 'name="blockCsrf"' not in page.text


def appeal_decision(client):
    reporter = login(client, 'lin.an@campus.example')
    submitted = client.post('/api/v1/reports', headers={'Authorization': 'Bearer ' + reporter}, json={
        'topicId': 102, 'postNumber': 2, 'ruleCode': 'abuse', 'note': '合成举报', 'intentId': 'csrf-appeal-report-01'})
    assert submitted.status_code == 200
    staff = login(client, 's1@campus.example')
    decision = client.post('/api/v1/staff/decisions', headers={'Authorization': 'Bearer ' + staff}, json={
        'reportId': submitted.json()['reportId'], 'action': 'uphold', 'pointsDelta': -1,
        'reason': '合成处理', 'expectedVersion': 1, 'intentId': 'csrf-appeal-decision-01'})
    assert decision.status_code == 200
    return decision.json()['decisionId']


def appeal_csrf(page):
    assert page.headers['cache-control'] == 'private, no-store'
    return re.search(r'name="appealCsrf" value="([^"]+)"', page.text).group(1)


def test_appeal_form_preserves_reason_after_session_change_or_duplicate(client):
    decision = appeal_decision(client)
    login(client, 'qiao.bei@outside.example')
    old = appeal_csrf(client.get('/account/reputation'))
    data = {'decisionId': decision, 'reason': '申请复核 <合成理由>'}
    missing = client.post('/account/appeals', data=data)
    assert missing.status_code == 403 and '申请复核 &lt;合成理由&gt;' in missing.text
    assert missing.headers['cache-control'] == 'private, no-store'
    client.post('/logout', follow_redirects=False)
    expired = client.post('/account/appeals', data={**data, 'appealCsrf': old})
    assert expired.status_code == 401 and '申请复核 &lt;合成理由&gt;' in expired.text
    assert expired.headers['cache-control'] == 'private, no-store'
    login(client, 'lin.an@campus.example')
    stale = client.post('/account/appeals', data={**data, 'appealCsrf': old})
    assert stale.status_code == 403 and '申请复核 &lt;合成理由&gt;' in stale.text
    assert '请核对当前账号' in stale.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM appeals WHERE decision_id=?', (decision,)).fetchone()[0] == 0
    login(client, 'qiao.bei@outside.example')
    token = appeal_csrf(client.get('/account/reputation'))
    first = client.post('/account/appeals', data={**data, 'appealCsrf': token}, follow_redirects=False)
    assert first.status_code == 303
    duplicate = client.post('/account/appeals', data={**data, 'reason': '新增的 <理由>', 'appealCsrf': token})
    assert duplicate.status_code == 200 and '已有申诉' in duplicate.text
    assert '新增的 &lt;理由&gt;' in duplicate.text and '未另行提交' in duplicate.text
    assert duplicate.headers['cache-control'] == 'private, no-store'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT reason, COUNT(*) FROM appeals WHERE decision_id=?', (decision,)).fetchone() == (data['reason'], 1)


def test_appeal_api_cookie_needs_csrf_bearer_remains_compatible(client):
    decision = appeal_decision(client)
    token = login(client, 'qiao.bei@outside.example')
    csrf_token = csrf(client.get('/communities/number-theory/compose'))
    body = {'decisionId': decision, 'reason': '合成理由'}
    assert client.post('/api/v1/me/appeals', json=body).status_code == 403
    assert client.post('/api/v1/me/appeals', json=body, headers={'X-CSRF-Token': 'bad'}).status_code == 403
    assert client.post('/api/v1/me/appeals', json=body, headers={'Authorization': 'Bearer invalid'}).status_code == 401
    accepted = client.post('/api/v1/me/appeals', json=body, headers={'X-CSRF-Token': csrf_token})
    assert accepted.status_code == 200 and accepted.json()['duplicate'] is False
    repeat = client.post('/api/v1/me/appeals', json=body, headers={'Authorization': 'Bearer ' + token})
    assert repeat.status_code == 200 and repeat.json()['duplicate'] is True
    assert repeat.json()['appealId'] == accepted.json()['appealId']


def test_old_server_hides_appeal_form(client, monkeypatch):
    import site_app.writes as writes

    appeal_decision(client)
    login(client, 'qiao.bei@outside.example')
    original = writes._html
    def old_process(request, name, context, status=200):
        if name == 'reputation.html':
            context.pop('appealCsrfSupported', None)
        return original(request, name, context, status=status)
    monkeypatch.setattr(writes, '_html', old_process)
    page = client.get('/account/reputation')
    assert '当前服务尚未加载申诉保护' in page.text
    assert 'name="appealCsrf"' not in page.text
