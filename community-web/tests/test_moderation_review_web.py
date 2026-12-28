from contextlib import closing
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'moderation-review.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'moderation-review-web-isolated-test')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def web_login(client, email):
    client.cookies.clear()
    response = client.post('/login', data={'email': email, 'password': 'fixture-password'},
                           follow_redirects=False)
    assert response.status_code == 303


def create_report(client, intent, note, post_number=2):
    web_login(client, 'lin.an@campus.example')
    page = client.get(f'/discussions/102?postNumber={post_number}')
    assert page.status_code == 200
    csrf = re.search(r'name="reportCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/discussions/102/report', data={
        'postNumber': str(post_number), 'ruleCode': 'abuse', 'note': note,
        'intentId': intent, 'reportCsrf': csrf,
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        row = conn.execute('SELECT id,state,version FROM reports WHERE intent_id=?', (intent,)).fetchone()
    assert row is not None and row[1:] == ('open', 1)
    return row[0]


def form_fields(page, action):
    match = re.search(rf'<form[^>]*action="{re.escape(action)}"[^>]*>(.*?)</form>', page.text, re.S)
    assert match is not None, page.text
    fields = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', match.group(1)))
    assert set(fields) == {'csrf', 'expectedVersion', 'intentId'}
    assert all(fields.values())
    return fields


def counts(client):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        reports = conn.execute("SELECT COUNT(*) FROM reports WHERE state='open'").fetchone()[0]
        appeals = conn.execute("SELECT COUNT(*) FROM appeals WHERE state='open'").fetchone()[0]
    return reports, appeals


def test_page_permissions_real_counts_and_csrf_protection(client):
    report_id = create_report(client, 'p33-web-permission-report', 'P33 私有举报 <脚本>')
    client.cookies.clear()
    assert client.get('/staff/moderation').status_code == 401
    web_login(client, 'lin.an@campus.example')
    assert client.get('/staff/moderation').status_code == 403

    web_login(client, 's1@campus.example')
    page = client.get('/staff/moderation')
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'private, no-store'
    assert '站务' in page.text and '举报与申诉' in page.text
    assert '举报成立会记录风评；申诉必须由原处理人以外的人复核。' in page.text
    report_count, appeal_count = counts(client)
    assert (report_count, appeal_count) == (1, 0)
    assert re.search(r'class="staff-moderation-total"[^>]*>\s*<strong>1</strong> 项待处理', page.text)
    assert re.search(r'class="staff-moderation-count"[^>]*>\s*<strong>1</strong> 条', page.text)
    assert 'P33 私有举报 &lt;脚本&gt;' in page.text
    assert 'name="restrictionKind"' in page.text and 'name="expiresAt"' in page.text
    assert re.search(r'<textarea name="reason"[^>]*required', page.text)

    fields = form_fields(page, f'/staff/reports/{report_id}/decision')
    denied = client.post(f'/staff/reports/{report_id}/decision', data={
        'expectedVersion': fields['expectedVersion'], 'intentId': fields['intentId'],
        'action': 'uphold', 'pointsDelta': '-3', 'reason': '缺少 CSRF',
    })
    assert denied.status_code == 403
    assert denied.headers['cache-control'] == 'private, no-store'
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        assert conn.execute('SELECT state,version FROM reports WHERE id=?', (report_id,)).fetchone() == ('open', 1)
        assert conn.execute('SELECT COUNT(*) FROM decisions WHERE report_id=?', (report_id,)).fetchone()[0] == 0


def test_invalid_report_input_is_preserved_then_close_has_no_deduction_and_stale_conflict(client):
    report_id = create_report(client, 'p33-web-close-report', 'P33 关闭举报', post_number=4)
    web_login(client, 's1@campus.example')
    action = f'/staff/reports/{report_id}/decision'
    fields = form_fields(client.get('/staff/moderation'), action)

    invalid = client.post(action, data={
        **fields, 'action': 'uphold', 'pointsDelta': '0',
        'reason': 'P33 保留处理理由 <样例>', 'restrictionKind': 'posting',
    })
    assert invalid.status_code == 422
    assert invalid.headers['cache-control'] == 'private, no-store'
    assert 'P33 保留处理理由 &lt;样例&gt;' in invalid.text
    assert 'name="pointsDelta" type="number" step="1" value="0"' in invalid.text
    assert 'checked' in invalid.text
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        assert conn.execute('SELECT state FROM reports WHERE id=?', (report_id,)).fetchone()[0] == 'open'
        assert conn.execute('SELECT COUNT(*) FROM decisions WHERE report_id=?', (report_id,)).fetchone()[0] == 0

    close_data = {**fields, 'action': 'close', 'pointsDelta': '-99', 'reason': 'P33 不成立，不扣分'}
    closed = client.post(action, data=close_data, follow_redirects=False)
    replay = client.post(action, data=close_data, follow_redirects=False)
    assert closed.status_code == replay.status_code == 303
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        assert conn.execute('SELECT state,version FROM reports WHERE id=?', (report_id,)).fetchone() == ('closed', 2)
        decision = conn.execute('SELECT id,action,points_delta FROM decisions WHERE report_id=?', (report_id,)).fetchone()
        assert decision[1:] == ('close', 0)
        assert conn.execute('SELECT COUNT(*) FROM ledger WHERE decision_id=?', (decision[0],)).fetchone()[0] == 0
    stale = client.post(action, data={
        **fields, 'intentId': 'p33-web-stale-second-page', 'action': 'uphold',
        'pointsDelta': '-3', 'reason': '旧页面不能覆盖关闭',
    })
    assert stale.status_code == 409
    assert counts(client) == (0, 0)


def test_real_web_report_appeal_recusal_reverse_and_stale_page(client):
    report_id = create_report(client, 'p33-web-appeal-report', 'P33 独立申诉链')
    web_login(client, 's1@campus.example')
    report_action = f'/staff/reports/{report_id}/decision'
    report_fields = form_fields(client.get('/staff/moderation'), report_action)
    upheld = client.post(report_action, data={
        **report_fields, 'action': 'uphold', 'pointsDelta': '-3',
        'reason': 'P33 原处理理由', 'restrictionKind': 'posting',
    }, follow_redirects=False)
    assert upheld.status_code == 303
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        decision = conn.execute('''SELECT id,points_delta,restriction_kind,restriction_enabled
            FROM decisions WHERE report_id=?''', (report_id,)).fetchone()
        assert decision[1:] == (-3, 'posting', 1)
        assert conn.execute("SELECT delta FROM ledger WHERE decision_id=? AND kind='decision'", (decision[0],)).fetchone()[0] == -3

    web_login(client, 'qiao.bei@outside.example')
    reputation = client.get('/account/reputation')
    appeal_csrf = re.search(r'name="appealCsrf" value="([^"]+)"', reputation.text).group(1)
    submitted = client.post('/account/appeals', data={
        'decisionId': decision[0], 'reason': 'P33 请独立复核 <证据>', 'appealCsrf': appeal_csrf,
    }, follow_redirects=False)
    assert submitted.status_code == 303
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        appeal_id = conn.execute('SELECT id FROM appeals WHERE decision_id=?', (decision[0],)).fetchone()[0]

    web_login(client, 's1@campus.example')
    own_page = client.get('/staff/moderation')
    assert counts(client) == (0, 1)
    assert 'P33 请独立复核 &lt;证据&gt;' in own_page.text
    assert '原处理人不能复核这件申诉' in own_page.text
    assert re.search(r'<fieldset class="staff-moderation-appeal-fields" disabled>', own_page.text)
    appeal_action = f'/staff/appeals/{appeal_id}/decision'
    own_fields = form_fields(own_page, appeal_action)
    own_denied = client.post(appeal_action, data={
        **own_fields, 'outcome': 'reverse', 'reason': '原处理人直接请求也不能复核',
    })
    assert own_denied.status_code == 403

    web_login(client, 's2@campus.example')
    first_fields = form_fields(client.get('/staff/moderation'), appeal_action)
    second_fields = form_fields(client.get('/staff/moderation'), appeal_action)
    assert first_fields['intentId'] != second_fields['intentId']
    reverse_data = {**first_fields, 'outcome': 'reverse', 'reason': 'P33 复核撤销 <证据>'}
    reversed_result = client.post(appeal_action, data=reverse_data, follow_redirects=False)
    replay = client.post(appeal_action, data=reverse_data, follow_redirects=False)
    assert reversed_result.status_code == replay.status_code == 303
    stale = client.post(appeal_action, data={
        **second_fields, 'outcome': 'uphold', 'reason': '旧页面不能覆盖撤销',
    })
    assert stale.status_code == 409
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        appeal = conn.execute('SELECT state,outcome,review_reason,version FROM appeals WHERE id=?', (appeal_id,)).fetchone()
        assert appeal == ('closed', 'reverse', 'P33 复核撤销 <证据>', 2)
        assert conn.execute('SELECT appeal_state FROM decisions WHERE id=?', (decision[0],)).fetchone()[0] == 'reversed'
        assert conn.execute("SELECT delta FROM ledger WHERE decision_id=? AND kind='reversal'", (decision[0],)).fetchone()[0] == 3
    assert counts(client) == (0, 0)

    web_login(client, 'qiao.bei@outside.example')
    after = client.get('/account/reputation')
    assert 'P33 复核撤销 &lt;证据&gt;' in after.text
    assert '申诉 已撤销原决定' in after.text
    assert client.get('/api/v1/me/reputation').json()['netPoints'] == 10
    web_login(client, 'lin.an@campus.example')
    public = client.get('/api/v1/users/qiao-bei')
    assert public.status_code == 200
    assert 'P33 原处理理由' not in public.text and 'P33 复核撤销' not in public.text
