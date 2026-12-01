import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


def report_token(client):
    page = client.get('/discussions/102?postNumber=2')
    return re.search(r'name="reportCsrf" value="([^"]+)"', page.text).group(1)


def test_reputation_displays_appeal_states_without_guessing(client, monkeypatch):
    import site_app.writes as writes

    assert client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    states = ['none', 'open', 'upheld', 'reversed', 'adjusted', 'future', None]
    entries = [{'decisionId': f'dec-{i}', 'appealState': state, 'createdAt': '2026-01-01',
                'pointsDelta': -3, 'effectivePointsDelta': -1, 'reason': f'合成理由{i}'}
               for i, state in enumerate(states)]
    monkeypatch.setattr(writes, '_reputation', lambda *args, **kwargs: {
        'entries': entries, 'netPoints': 10, 'publicTrustLevel': '普通'})
    page = client.get('/account/reputation')
    assert page.status_code == 200
    for label in ['申诉 未提交', '申诉 待复核', '申诉 已维持原决定', '申诉 已撤销原决定', '申诉 已调整扣分']:
        assert label in page.text
    assert page.text.count('申诉 状态待核对') == 2
    assert '申诉 future' not in page.text and '申诉 None' not in page.text
    assert page.text.count('name="decisionId"') == 1
    assert '复核后本条分值：-1' in page.text


def test_archive_editor_form_requires_current_server_capability(client, monkeypatch):
    import site_app.writes as writes

    assert client.post('/login', data={'email': 'r@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    assert 'name="basisEventIds"' in client.get('/staff/problems/Q-A').text
    original = writes._html

    def older_server(request, name, context, status=200):
        context.pop('evidenceChainSupported', None)
        return original(request, name, context, status=status)

    monkeypatch.setattr(writes, '_html', older_server)
    response = client.get('/staff/problems/Q-A')
    assert '当前网站进程尚未加载最新的证据核验功能' in response.text
    assert 'name="basisEventIds"' not in response.text


def test_staff_can_set_posting_restriction_in_form_and_subject_sees_it(client):
    def login_as(email):
        client.post('/logout', follow_redirects=False)
        assert client.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False).status_code == 303

    login_as('lin.an@campus.example')
    assert client.post('/discussions/102/report', data={'postNumber': '2', 'ruleCode': 'abuse', 'note': '测试',
                       'intentId': 'html-limit-report', 'reportCsrf': report_token(client)}, follow_redirects=False).status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        report_id = conn.execute("SELECT id FROM reports WHERE intent_id = 'html-limit-report'").fetchone()[0]
    login_as('s1@campus.example')
    queue = client.get('/staff/moderation')
    assert 'name="restrictionKind"' in queue.text and 'name="expiresAt"' in queue.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    data = {'action': 'uphold', 'pointsDelta': '-1', 'reason': '限制测试', 'expectedVersion': '1',
            'intentId': 'html-limit-decision', 'csrf': csrf, 'restrictionKind': 'posting', 'expiresAt': '2099-01-01T00:00:00Z'}
    assert client.post(f'/staff/reports/{report_id}/decision', data=data, follow_redirects=False).status_code == 303
    login_as('qiao.bei@outside.example')
    page = client.get('/account/reputation')
    assert page.status_code == 200 and '发表限制生效中' in page.text and '2099-01-01T00:00:00Z' in page.text
    reply_page = client.get('/discussions/102/reply?postNumber=3')
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', reply_page.text).group(1)
    denied = client.post('/api/v1/discussions/102/replies', headers={'X-CSRF-Token': csrf}, json={'sourceMarkdown': '受限回复', 'intentId': 'html-limit-reply'})
    assert denied.status_code == 403
    form_denied = client.post('/discussions/102/reply', data={'postNumber': '3', 'excerpt': '引用',
        'sourceMarkdown': '保留回复 <内容>', 'intentId': 'html-limit-form-reply', 'writeCsrf': csrf})
    assert form_denied.status_code == 403
    assert '保留回复 &lt;内容&gt;' in form_denied.text
    assert form_denied.headers['cache-control'] == 'private, no-store'


def test_staff_moderation_ui_report_and_independent_appeal(client):
    def login_as(email):
        client.post('/logout', follow_redirects=False)
        response = client.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False)
        assert response.status_code == 303

    assert client.get('/staff/moderation').status_code in (401, 403)
    login_as('lin.an@campus.example')
    assert client.get('/staff/moderation').status_code == 403
    submitted = client.post('/discussions/102/report', data={
        'postNumber': '2', 'ruleCode': 'abuse', 'note': '私有举报 <脚本>', 'intentId': 'html-mod-report-01',
        'reportCsrf': report_token(client)
    }, follow_redirects=False)
    assert submitted.status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        report_id = conn.execute("SELECT id FROM reports WHERE intent_id = 'html-mod-report-01'").fetchone()[0]

    login_as('s1@campus.example')
    queue = client.get('/staff/moderation')
    assert queue.status_code == 200
    assert 'href="/staff/moderation"' in client.get('/staff/topics').text
    assert queue.headers['cache-control'] == 'private, no-store'
    assert '私有举报 &lt;脚本&gt;' in queue.text
    assert f'/staff/reports/{report_id}/decision' in queue.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    decision_data = {'action': 'uphold', 'pointsDelta': '-3', 'reason': '私有处理理由',
                     'expectedVersion': '1', 'intentId': 'html-mod-decision-01', 'csrf': csrf}
    bad_csrf = client.post(f'/staff/reports/{report_id}/decision', data={**decision_data, 'csrf': 'bad'})
    assert bad_csrf.status_code == 403
    assert bad_csrf.headers['cache-control'] == 'private, no-store'
    decision = client.post(f'/staff/reports/{report_id}/decision', data=decision_data, follow_redirects=False)
    replay = client.post(f'/staff/reports/{report_id}/decision', data=decision_data, follow_redirects=False)
    assert decision.status_code == replay.status_code == 303

    login_as('lin.an@campus.example')
    assert client.post('/discussions/102/report', data={
        'postNumber': '4', 'ruleCode': 'spam', 'note': '另一项处理', 'intentId': 'html-mod-report-02',
        'reportCsrf': report_token(client)
    }, follow_redirects=False).status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        second_report = conn.execute("SELECT id FROM reports WHERE intent_id = 'html-mod-report-02'").fetchone()[0]
    login_as('s1@campus.example')
    second_queue = client.get('/staff/moderation')
    second_csrf = re.search(r'name="csrf" value="([^"]+)"', second_queue.text).group(1)
    assert client.post(f'/staff/reports/{second_report}/decision', data={
        'action': 'uphold', 'pointsDelta': '-2', 'reason': '第二项保留', 'expectedVersion': '1',
        'intentId': 'html-mod-decision-02', 'csrf': second_csrf
    }, follow_redirects=False).status_code == 303

    login_as('qiao.bei@outside.example')
    reputation = client.get('/api/v1/me/reputation').json()
    assert reputation['netPoints'] == 5
    decision_id = next(entry['decisionId'] for entry in reputation['entries'] if entry['reason'] == '私有处理理由')
    appeal_page = client.get('/account/reputation')
    assert '申诉 未提交' in appeal_page.text
    appeal_csrf = re.search(r'name="appealCsrf" value="([^"]+)"', appeal_page.text).group(1)
    assert client.post('/account/appeals', data={'decisionId': decision_id, 'reason': '请独立复核 <证据>',
                       'appealCsrf': appeal_csrf}, follow_redirects=False).status_code == 303
    assert '申诉 待复核' in client.get('/account/reputation').text
    duplicate = client.post('/account/appeals', data={'decisionId': decision_id, 'reason': '重复申请', 'appealCsrf': appeal_csrf})
    assert duplicate.status_code == 200 and '重复申请' in duplicate.text and '未另行提交' in duplicate.text
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        appeal_id, count = conn.execute('SELECT MIN(id), COUNT(*) FROM appeals WHERE decision_id = ?', (decision_id,)).fetchone()
    assert count == 1

    login_as('s1@campus.example')
    queue = client.get('/staff/moderation')
    assert '请独立复核 &lt;证据&gt;' in queue.text
    assert '原处理人不能复核' in queue.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    review_data = {'outcome': 'reverse', 'reason': '复核撤销 <证据>', 'expectedVersion': '1',
                   'intentId': 'html-mod-appeal-01', 'csrf': csrf}
    denied = client.post(f'/staff/appeals/{appeal_id}/decision', data=review_data)
    assert denied.status_code == 403

    login_as('s2@campus.example')
    queue = client.get('/staff/moderation')
    assert f'/staff/appeals/{appeal_id}/decision' in queue.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    review_data['csrf'] = csrf
    reviews = [review_data, {**review_data, 'intentId': 'html-mod-appeal-02'}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda body: client.post(f'/staff/appeals/{appeal_id}/decision', data=body, follow_redirects=False).status_code, reviews))
    assert sorted(statuses) == [303, 409]
    winner = reviews[statuses.index(303)]
    assert client.post(f'/staff/appeals/{appeal_id}/decision', data=winner, follow_redirects=False).status_code == 303
    conflict = client.post(f'/staff/appeals/{appeal_id}/decision', data={**review_data, 'intentId': 'html-mod-appeal-03'})
    assert conflict.status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM ledger WHERE decision_id = ? AND kind = 'reversal'", (decision_id,)).fetchone()[0] == 1

    login_as('qiao.bei@outside.example')
    after = client.get('/api/v1/me/reputation').json()
    assert after['netPoints'] == 8
    assert any(entry['reason'] == '第二项保留' for entry in after['entries'])
    reviewed = next(entry for entry in after['entries'] if entry['decisionId'] == decision_id)
    assert reviewed['reviewReason'] == '复核撤销 <证据>'
    assert reviewed['reviewedAt']
    reviewed_page = client.get('/account/reputation').text
    assert '复核撤销 &lt;证据&gt;' in reviewed_page
    assert '申诉 已撤销原决定' in reviewed_page
    assert client.get('/staff/moderation').status_code == 403
    assert '私有处理理由' not in client.get('/api/v1/users/qiao-bei').text
    assert '复核撤销' not in client.get('/api/v1/users/qiao-bei').text
    login_as('lin.an@campus.example')
    assert '复核撤销' not in client.get('/api/v1/me/reputation').text
    assert client.get('/api/v1/staff/users/qiao-bei/reputation').status_code == 403
    login_as('s2@campus.example')
    staff_view = client.get('/api/v1/staff/users/qiao-bei/reputation')
    assert staff_view.headers['cache-control'] == 'private, no-store'
    assert '复核撤销' in staff_view.text


def test_legacy_appeals_schema_migration_preserves_existing_records(tmp_path):
    from site_app.db import init_db

    db_path = tmp_path / 'old-community.sqlite'
    with sqlite3.connect(db_path) as conn:
        conn.execute('''CREATE TABLE appeals (id TEXT PRIMARY KEY, decision_id TEXT NOT NULL UNIQUE,
            appellant_id TEXT NOT NULL, reason TEXT NOT NULL, state TEXT NOT NULL, version INTEGER NOT NULL,
            reviewer_id TEXT, outcome TEXT, created_at TEXT NOT NULL)''')
        conn.execute("INSERT INTO appeals VALUES ('old', 'decision', 'user', '原申诉', 'closed', 2, 'reviewer', 'reverse', '2026-01-01')")
    init_db(db_path)
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT reason, outcome, review_reason, reviewed_at FROM appeals WHERE id = 'old'").fetchone()
    assert row == ('原申诉', 'reverse', None, None)


def test_staff_navigation_stays_compatible_with_older_running_server():
    from site_app.writes import _pages

    html = _pages.get_template('staff.html').render(
        viewer={'nickname': '旧站务', 'roles': ['staff']}, items=[], message='',
        query='', scope='all', intent='legacy-intent',
    )
    assert '/staff/moderation' not in html


def test_staff_moderation_rejects_bad_input_and_serializes_competing_decisions(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    client.post('/discussions/102/report', data={
        'postNumber': '2', 'ruleCode': 'spam', 'note': '隔离举报', 'intentId': 'html-mod-race-report',
        'reportCsrf': report_token(client)
    }, follow_redirects=False)
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        report_id = conn.execute("SELECT id FROM reports WHERE intent_id = 'html-mod-race-report'").fetchone()[0]
    forbidden = client.post(f'/staff/reports/{report_id}/decision', data={})
    assert forbidden.status_code == 403
    client.post('/logout', follow_redirects=False)
    client.post('/login', data={'email': 's1@campus.example', 'password': 'fixture-password'})
    queue = client.get('/staff/moderation')
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    data = {'action': 'uphold', 'pointsDelta': 'invalid', 'reason': '保留理由 <样例>',
            'expectedVersion': '1', 'intentId': 'html-mod-invalid-01', 'csrf': csrf}
    invalid = client.post(f'/staff/reports/{report_id}/decision', data=data)
    assert invalid.status_code == 422
    assert invalid.headers['cache-control'] == 'private, no-store'
    assert '保留理由 &lt;样例&gt;' in invalid.text
    fractional = client.post(f'/staff/reports/{report_id}/decision', json={**data, 'pointsDelta': -3, 'expectedVersion': 1.5})
    assert fractional.status_code == 422
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM decisions WHERE report_id = ?', (report_id,)).fetchone()[0] == 0

    actions = [
        {**data, 'action': 'uphold', 'pointsDelta': '-3', 'reason': '成立', 'intentId': 'html-mod-race-uphold'},
        {**data, 'action': 'close', 'pointsDelta': '0', 'reason': '关闭', 'intentId': 'html-mod-race-close'},
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda body: client.post(f'/staff/reports/{report_id}/decision', data=body, follow_redirects=False).status_code, actions))
    assert sorted(statuses) == [303, 409]
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        decisions = conn.execute('SELECT id, action, points_delta FROM decisions WHERE report_id = ?', (report_id,)).fetchall()
        assert len(decisions) == 1
        decision_id, action, points = decisions[0]
        ledger = conn.execute('SELECT delta FROM ledger WHERE decision_id = ?', (decision_id,)).fetchall()
        assert ledger == ([(-3,)] if action == 'uphold' else [])
        assert points == (-3 if action == 'uphold' else 0)
        notices = conn.execute('SELECT body FROM notifications WHERE user_id = ? AND body LIKE ?', ('user-a', f'%{report_id}%')).fetchall()
        assert len(notices) == 1


def test_closing_a_report_does_not_deduct_points(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    client.post('/discussions/102/report', data={
        'postNumber': '2', 'ruleCode': 'spam', 'note': '合成报告', 'intentId': 'html-mod-close-report',
        'reportCsrf': report_token(client)
    }, follow_redirects=False)
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        report_id = conn.execute("SELECT id FROM reports WHERE intent_id = 'html-mod-close-report'").fetchone()[0]
    client.post('/logout', follow_redirects=False)
    client.post('/login', data={'email': 's1@campus.example', 'password': 'fixture-password'})
    queue = client.get('/staff/moderation')
    csrf = re.search(r'name="csrf" value="([^"]+)"', queue.text).group(1)
    closed = client.post(f'/staff/reports/{report_id}/decision', data={
        'action': 'close', 'pointsDelta': '-99', 'reason': '不成立', 'expectedVersion': '1',
        'intentId': 'html-mod-close-decision', 'csrf': csrf
    }, follow_redirects=False)
    assert closed.status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        decision = conn.execute('SELECT id, points_delta FROM decisions WHERE report_id = ?', (report_id,)).fetchone()
        assert decision[1] == 0
        assert conn.execute('SELECT COUNT(*) FROM ledger WHERE decision_id = ?', (decision[0],)).fetchone()[0] == 0
    client.post('/logout', follow_redirects=False)
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    assert client.get('/api/v1/me/reputation').json()['netPoints'] == 10


def test_report_receipt_is_private_idempotent_and_does_not_claim_validity(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    payload = {'postNumber': '2', 'ruleCode': 'abuse', 'note': '私密说明 <不要公开>', 'intentId': 'html-receipt-01',
               'reportCsrf': report_token(client)}
    first = client.post('/discussions/102/report', data=payload, follow_redirects=False)
    second = client.post('/discussions/102/report', data=payload, follow_redirects=False)
    assert first.status_code == second.status_code == 303
    assert first.headers['location'] == second.headers['location']
    assert first.headers['location'].startswith('/account/reports/')
    assert first.headers['cache-control'] == 'private, no-store'
    listing = client.get('/account/reports')
    assert listing.status_code == 200
    assert listing.headers['cache-control'] == 'private, no-store'
    assert '我的举报' in listing.text and '处理中' in listing.text
    assert '私密说明' not in listing.text
    assert first.headers['location'] in listing.text
    receipt = client.get(first.headers['location'])
    assert receipt.status_code == 200
    assert receipt.headers['cache-control'] == 'private, no-store'
    assert '举报已受理' in receipt.text
    assert '不代表举报成立' in receipt.text
    assert '私密说明' not in receipt.text
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM reports WHERE intent_id = 'html-receipt-01'").fetchone()[0] == 1

    conflict = client.post('/discussions/102/report', data={**payload, 'note': '修改过的 <说明>'})
    assert conflict.status_code == 409
    assert conflict.headers['cache-control'] == 'private, no-store'
    assert '修改过的 &lt;说明&gt;' in conflict.text
    assert f'href="{first.headers["location"]}"' in conflict.text
    assert '再次提交举报' not in conflict.text

    client.post('/logout', follow_redirects=False)
    unauthenticated = client.get(first.headers['location'])
    assert unauthenticated.status_code == 401
    assert unauthenticated.headers['cache-control'] == 'private, no-store'
    client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    assert first.headers['location'] not in client.get('/account/reports').text
    other = client.get(first.headers['location'])
    assert other.status_code == 404
    assert other.headers['cache-control'] == 'private, no-store'
    assert '私密说明' not in other.text


def test_reporter_notification_is_private_and_clear_without_a_target(client):
    client.post('/login', data={'email':'lin.an@campus.example','password':'fixture-password'})
    reported = client.post('/api/v1/reports', headers={'X-CSRF-Token': report_token(client)}, json={'topicId':102,'postNumber':2,'ruleCode':'abuse',
        'note':'合成备注','intentId':'l119-html-report'})
    report_id = reported.json()['reportId']
    client.post('/login', data={'email':'s1@campus.example','password':'fixture-password'})
    decided = client.post('/api/v1/staff/decisions', json={'reportId':report_id,'action':'close',
        'reason':'私密处理理由','expectedVersion':1,'intentId':'l119-html-decision'})
    assert decided.status_code == 200
    client.post('/login', data={'email':'lin.an@campus.example','password':'fixture-password'})
    page = client.get('/account/notifications')
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    assert f'你的举报 {report_id} 已处理' in page.text
    assert '私密处理理由' not in page.text
    assert '标为已读</button>' in page.text
    notices = client.get('/api/v1/me/notifications').json()['items']
    notice = next(item for item in notices if report_id in item['body'])
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    marked = client.post(f"/account/notifications/{notice['id']}/read", data={'csrf': csrf}, follow_redirects=False)
    assert marked.status_code == 303 and marked.headers['location'] == '/account/notifications'
    assert marked.headers['cache-control'] == 'private, no-store'
    client.post('/login', data={'email':'qiao.bei@outside.example','password':'fixture-password'})
    assert report_id not in client.get('/account/notifications').text
    denied = client.post(f"/account/notifications/{notice['id']}/read")
    assert denied.status_code == 404 and denied.headers['cache-control'] == 'private, no-store'


def test_report_validation_retains_note_and_original_request_identifier(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    payload = {'postNumber': '2', 'ruleCode': 'invalid', 'note': '待修改 <说明>', 'intentId': 'html-report-invalid-01',
               'reportCsrf': report_token(client)}
    error = client.post('/discussions/102/report', data=payload)
    assert error.status_code == 422
    assert error.headers['cache-control'] == 'private, no-store'
    assert '待修改 &lt;说明&gt;' in error.text
    assert 'value="html-report-invalid-01"' in error.text
    assert f'name="reportCsrf" value="{payload["reportCsrf"]}"' in error.text
    assert '再次提交举报' in error.text
    corrected = client.post('/discussions/102/report', data={**payload, 'ruleCode': 'abuse'}, follow_redirects=False)
    assert corrected.status_code == 303
    assert corrected.headers['location'].startswith('/account/reports/')


def test_hidden_post_is_not_called_public(client):
    client.post(
        "/login",
        data={"email": "lin.an@campus.example", "password": "fixture-password"},
        follow_redirects=False,
    )
    page = client.get("/account/posts")
    assert page.status_code == 200
    assert "HIDDEN-TITLE-113，未公开" in page.text
    assert "HIDDEN-TITLE-113，已公开" not in page.text
    assert 'href="/discussions/113"' not in page.text
    assert "PRIVATE-FIXTURE-ONLY" not in page.text
    home = client.get("/")
    assert "HIDDEN-TITLE-113" not in home.text
    assert "PRIVATE-FIXTURE-ONLY" not in home.text
    hidden = client.get("/discussions/113")
    assert hidden.status_code == 404
    assert "HIDDEN-TITLE-113" not in hidden.text


def test_returned_draft_prefills_and_conflict_preserves_edits(client):
    author = client.post(
        "/api/v1/auth/login",
        json={"email": "lin.an@campus.example", "password": "fixture-password"},
    ).json()["token"]
    created = client.post(
        "/api/v1/discussions",
        headers={"Authorization": f"Bearer {author}"},
        json={
            "communityId": "number-theory",
            "title": "网页退回稿",
            "sourceMarkdown": "原稿 $$x^2$$ 和 <假设>。",
            "intentId": "html-returned-topic-01",
        },
    )
    assert created.status_code == 200
    topic_id = created.json()["topicId"]
    staff = client.post(
        "/api/v1/auth/login",
        json={"email": "s1@campus.example", "password": "fixture-password"},
    ).json()["token"]
    decision = client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers={"Authorization": f"Bearer {staff}"},
        json={"action": "return", "reason": "请补充假设。", "expectedVersion": 1, "intentId": "html-return-01"},
    )
    assert decision.status_code == 200
    client.post("/login", data={"email": "lin.an@campus.example", "password": "fixture-password"})
    page = client.get("/account/posts")
    assert page.headers["cache-control"] == "private, no-store"
    assert "原稿 $$x^2$$ 和 &lt;假设&gt;。" in page.text
    client.post("/logout", follow_redirects=False)
    client.post("/login", data={"email": "qiao.bei@outside.example", "password": "fixture-password"})
    assert "原稿 $$x^2$$" not in client.get("/account/posts").text
    client.post("/logout", follow_redirects=False)
    client.post("/login", data={"email": "lin.an@campus.example", "password": "fixture-password"})
    revision_page = client.get('/account/posts')
    revision_csrf = re.search(r'name="writeCsrf" value="([^"]+)"', revision_page.text).group(1)

    conflict = client.post(
        f"/discussions/{topic_id}/revisions",
        data={"sourceMarkdown": "修订内容 <保留>", "expectedVersion": "1", "intentId": "html-conflict-01", "writeCsrf": revision_csrf},
    )
    assert conflict.status_code == 409
    assert conflict.headers["cache-control"] == "private, no-store"
    assert "修订内容 &lt;保留&gt;" in conflict.text
    assert "返回我的发表" in conflict.text

    saved = client.post(
        f"/discussions/{topic_id}/revisions",
        data={"sourceMarkdown": "修订内容 <保留>", "expectedVersion": "2", "intentId": "html-revision-01", "writeCsrf": revision_csrf},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert "待审" in client.get("/account/posts").text


def test_html_new_question_can_be_posted_without_archive_link(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    compose = client.get('/communities/number-theory/compose')
    assert '新问题' in compose.text and '可留空' in compose.text
    default_problem = re.search(r'name="problemUid" value="([^"]*)"', compose.text).group(1)
    assert default_problem == ''
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        count_before = conn.execute('SELECT COUNT(*) FROM problems').fetchone()[0]
    posted = client.post('/communities/number-theory/compose', data={
        'title': '新提出的合成问题', 'sourceMarkdown': '这里是需要讨论的问题。',
        'problemUid': default_problem, 'intentId': 'html-new-question',
        'writeCsrf': re.search(r'name="writeCsrf" value="([^"]+)"', compose.text).group(1),
    }, follow_redirects=False)
    assert posted.status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        topic_id = conn.execute("SELECT id FROM topics WHERE intent_id = 'html-new-question'").fetchone()[0]
        assert conn.execute('SELECT COUNT(*) FROM topic_problems WHERE topic_id = ?', (topic_id,)).fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM problems').fetchone()[0] == count_before
    assert '新提出的合成问题' in client.get('/account/posts').text


def test_compose_validation_keeps_explicit_problem_and_draft(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/communities/number-theory/compose')
    response = client.post('/communities/number-theory/compose', data={
        'title': '需要保留的合成稿', 'sourceMarkdown': '', 'problemUid': 'Q-B',
        'intentId': 'html-keep-problem',
        'writeCsrf': re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1),
    })
    assert response.status_code == 422
    assert 'name="problemUid" value="Q-B"' in response.text
    assert '需要保留的合成稿' in response.text


def test_html_login_compose_and_quote(client):
    login = client.post(
        "/login",
        data={"email": "lin.an@campus.example", "password": "fixture-password", "next": "/communities/number-theory/compose"},
        follow_redirects=False,
    )
    assert login.status_code == 303
    assert login.headers["location"] == "/communities/number-theory/compose"
    compose = client.get("/communities/number-theory/compose")
    assert compose.status_code == 200
    assert "发表主题" in compose.text
    posted = client.post(
        "/communities/number-theory/compose",
        data={
            "title": "页面上的证明讲解",
            "sourceMarkdown": "我在网页里写下这一步。",
            "problemUid": "Q-A",
            "intentId": "html-proof-01",
            "writeCsrf": re.search(r'name="writeCsrf" value="([^"]+)"', compose.text).group(1),
        },
        follow_redirects=False,
    )
    assert posted.status_code == 303
    mine = client.get("/account/posts")
    assert "页面上的证明讲解" in mine.text
    assert "待审" in mine.text
    client.post("/logout", follow_redirects=False)

    other = client.post(
        "/login",
        data={"email": "qiao.bei@outside.example", "password": "fixture-password"},
        follow_redirects=False,
    )
    assert other.status_code == 303
    reply_page = client.get("/discussions/102/reply?postNumber=3")
    assert "引用第 3 楼" in reply_page.text
    quoted = client.post(
        "/discussions/102/reply",
        data={
            "sourceMarkdown": "网页上的质疑：这一步是否还需要紧性假设？",
            "postNumber": "3",
            "excerpt": "仍需紧性假设",
            "intentId": "html-quote-01",
            "writeCsrf": re.search(r'name="writeCsrf" value="([^"]+)"', reply_page.text).group(1),
        },
        follow_redirects=False,
    )
    assert quoted.status_code == 303
    floor = client.get("/discussions/102")
    assert "网页上的质疑" in floor.text
    assert "仍需紧性假设" in floor.text


def test_register_page_reaches_mailbox(client):
    created = client.post(
        "/register",
        data={
            "email": "page.user@campus.example",
            "handle": "page-user",
            "nickname": "页面用户",
            "password": "mailbox-pass",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    mailbox = client.get("/demo/mailbox")
    assert "page.user@campus.example" in mailbox.text
    assert "打开验证链接" in mailbox.text


def test_archive_editor_keeps_parent_pending_until_overall_evidence(client):
    client.post(
        "/login",
        data={"email": "r@campus.example", "password": "fixture-password"},
        follow_redirects=False,
    )
    editor = client.get("/staff/problems/Q-B")
    assert editor.status_code == 200
    assert "当前状态待核验" in editor.text or "待核验" in editor.text
    special = client.post(
        "/staff/problems/Q-B/events",
        data={
            "eventType": "formal_verification",
            "occurredOn": "2026-11",
            "datePrecision": "month",
            "scope": "special_case",
            "statementRef": "Q-B 特例",
            "sourceTitle": "页面上的特例核验",
            "sourceHref": "/sources/source-02",
            "intentId": "html-event-special-01",
        },
    )
    assert special.status_code == 200, special.text
    assert "页面上的特例核验" in special.text
    parent = client.get("/problems/Q-A")
    assert "当前状态待核验" in parent.text
    basis = client.post('/staff/problems/Q-A/events', data={
        'eventType': 'formal_verification', 'occurredOn': '2026-11-24', 'datePrecision': 'day',
        'scope': 'overall', 'statementRef': 'Q-A 原题', 'sourceTitle': '页面总体依据',
        'sourceHref': '/sources/source-01', 'verificationStatus': 'accepted', 'intentId': 'html-event-basis'})
    assert basis.status_code == 200
    basis_id = re.search(r'(E\d+) Q-A 原题 页面总体依据', basis.text).group(1)
    overall = client.post(
        "/staff/problems/Q-A/events",
        data={
            "eventType": "overall_verification",
            "occurredOn": "2026-11-24",
            "datePrecision": "day",
            "scope": "overall",
            "statementRef": "Q-A 原题",
            "sourceTitle": "页面总体核验",
            "sourceHref": "/sources/source-01",
            "affectsOverall": "1",
            "verificationStatus": "accepted",
            "basisEventIds": basis_id,
            "intentId": "html-event-overall-01",
        },
    )
    assert overall.status_code == 200, overall.text
    verified_page = client.get("/problems/Q-A")
    assert "已有总体核验" in verified_page.text
    assert f'href="#event-{basis_id}"' in verified_page.text
    event_id = re.search(r"(E\d+) Q-A 原题 页面总体核验", overall.text)
    assert event_id, overall.text
    retracted = client.post(
        "/staff/problems/Q-A/events",
        data={
            "eventType": "retraction",
            "occurredOn": "2026-11-24",
            "datePrecision": "day",
            "scope": "overall",
            "statementRef": "Q-A 原题",
            "sourceTitle": "撤回页面总体核验",
            "sourceHref": "/sources/source-01",
            "affectsOverall": "1",
            "supersedesId": event_id.group(1),
            "intentId": "html-event-retract-01",
        },
    )
    assert retracted.status_code == 200, retracted.text
    assert "当前状态待核验" in client.get("/problems/Q-A").text


def test_archive_event_validation_preserves_editors_input(client):
    client.post('/login', data={'email': 'r@campus.example', 'password': 'fixture-password'}, follow_redirects=False)
    response = client.post('/staff/problems/Q-A/events', data={
        'eventType': 'author_claim', 'occurredOn': '2026-02-30', 'datePrecision': 'day',
        'scope': 'overall', 'statementRef': '命题 <原稿>', 'sourceTitle': '来源 <草稿>',
        'sourceHref': '/sources/source-01', 'verificationStatus': 'accepted', 'basisEventIds': '', 'intentId': 'event-invalid-preserved'})
    assert response.status_code == 422
    assert '2026-02-30' in response.text and '命题 &lt;原稿&gt;' in response.text
    assert '来源 &lt;草稿&gt;' in response.text and 'event-invalid-preserved' in response.text
    assert 'value="accepted" selected' in response.text
    assert response.headers['cache-control'] == 'private, no-store'


def test_member_news_submission_stays_in_editor_queue(client):
    client.post(
        "/login",
        data={"email": "lin.an@campus.example", "password": "fixture-password"},
        follow_redirects=False,
    )
    page = client.get("/account/news")
    assert page.status_code == 200
    assert "投稿新闻" in page.text
    posted = client.post(
        "/account/news",
        data={
            "title": "页面投稿",
            "summary": "还不能上首页。",
            "body": "正文",
            "sourceName": "会员",
            "sourceUrl": "https://example.test/page-lead",
            "intentId": "html-news-submit-01",
        },
    )
    assert posted.status_code == 200, posted.text
    assert "已进入编辑草稿" in posted.text
    assert "页面投稿" not in client.get("/").text
    duplicate = client.post("/account/news", data={
        "title": "另一份新闻", "summary": "另一份摘要", "body": "需要保留的正文 <草稿>",
        "sourceName": "会员", "sourceUrl": "https://example.test/page-lead", "intentId": "html-news-submit-02",
    })
    assert duplicate.status_code == 200
    assert "未作为新稿送出" in duplicate.text
    assert "已进入编辑草稿" not in duplicate.text
    assert "需要保留的正文 &lt;草稿&gt;" in duplicate.text
    assert 'value="另一份新闻"' in duplicate.text
    client.post("/logout", follow_redirects=False)
    client.post(
        "/login",
        data={"email": "e@campus.example", "password": "fixture-password"},
        follow_redirects=False,
    )
    queue = client.get("/staff/news")
    assert "页面投稿" in queue.text


def test_discussion_separates_report_block_logout_and_closure(client):
    guest = client.get("/discussions/102")
    assert "登录后可以举报或屏蔽" in guest.text
    assert "提交举报" not in guest.text
    assert "赞同这一楼" not in guest.text
    client.post(
        "/login",
        data={"email": "qiao.bei@outside.example", "password": "fixture-password"},
        follow_redirects=False,
    )
    floor = client.get("/discussions/102")
    assert "提交举报" in floor.text
    assert "屏蔽 林安" in floor.text
    assert "赞同这一楼" in floor.text
    assert "赞同 0" in floor.text
    like_csrf = re.search(r'name="likeCsrf" value="([^"]+)"', floor.text).group(1)
    liked = client.post(
        "/discussions/102/posts/3/like",
        data={"desired": "1", "likeCsrf": like_csrf},
        follow_redirects=False,
    )
    assert liked.status_code == 303
    assert liked.headers["location"] == "/discussions/102?postNumber=3#post-3"
    after = client.get("/discussions/102")
    assert "赞同 1" in after.text
    blocked = client.post(
        "/account/blocks",
        data={"handle": "lin-an", "next": "/discussions/102#post-1",
              "blockCsrf": re.search(r'name="blockCsrf" value="([^"]+)"', floor.text).group(1)},
        follow_redirects=False,
    )
    assert blocked.status_code == 303
    assert blocked.headers["location"] == "/discussions/102#post-1"
    managed = client.get("/account/blocks")
    assert "解除屏蔽 林安" in managed.text
    account = client.get("/account")
    assert "退出这一台设备" in account.text
    assert "注销社区账号" in account.text
    closure = client.get("/account/closure")
    assert "不是只退出这一台设备" in closure.text
    assert "不是只解除微信绑定" in closure.text


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "site.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "test-secret")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as test_client:
        yield test_client
