import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'appeals.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'appeal-adjustment-test')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def auth(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def opened_appeal(client):
    reporter = auth(client, 'lin.an@campus.example')
    subject = auth(client, 'qiao.bei@outside.example')
    original = auth(client, 's1@campus.example')
    reviewer = auth(client, 's2@campus.example')
    report = client.post('/api/v1/reports', headers=reporter, json={'topicId': 102, 'postNumber': 2,
        'ruleCode': 'abuse', 'note': '合成举报', 'intentId': 'adjust-report-01'}).json()
    decided = client.post('/api/v1/staff/decisions', headers=original, json={'reportId': report['reportId'],
        'action': 'uphold', 'pointsDelta': -3, 'reason': '原扣分理由', 'expectedVersion': 1,
        'restrictionKind': 'posting', 'intentId': 'adjust-decision-01'})
    assert decided.status_code == 200
    decision = decided.json()['decisionId']
    appeal = client.post('/api/v1/me/appeals', headers=subject, json={'decisionId': decision, 'reason': '请求复核'}).json()
    return reporter, subject, original, reviewer, decision, appeal['appealId']


def test_adjustment_keeps_original_and_records_private_difference_once(client):
    reporter, subject, original, reviewer, decision, appeal = opened_appeal(client)
    body = {'outcome': 'adjust', 'adjustedPointsDelta': -1, 'reason': '复核后减少扣分',
            'expectedVersion': 1, 'intentId': 'adjust-review-01'}
    url = f'/api/v1/staff/appeals/{appeal}/decisions'
    assert client.post(url, headers=original, json=body).status_code == 403
    first = client.post(url, headers=reviewer, json=body)
    assert first.status_code == 200, first.text
    assert first.json()['adjustedPointsDelta'] == -1
    assert client.post(url, headers=reviewer, json=body).json() == first.json()
    assert client.post(url, headers=reviewer, json={**body, 'adjustedPointsDelta': -2}).status_code == 409
    mine = client.get('/api/v1/me/reputation', headers=subject)
    entry = next(item for item in mine.json()['entries'] if item['decisionId'] == decision)
    assert mine.headers['cache-control'] == 'private, no-store'
    assert mine.json()['netPoints'] == 9
    assert entry['pointsDelta'] == -3 and entry['effectivePointsDelta'] == -1
    assert entry['appealState'] == 'adjusted' and entry['restrictionActive'] is True
    assert entry['reviewReason'] == '复核后减少扣分'
    public = client.get('/api/v1/users/qiao-bei', headers=reporter)
    assert public.status_code == 200 and '复核后减少扣分' not in public.text
    assert client.post('/api/v1/discussions/102/replies', headers=subject,
        json={'sourceMarkdown': '限制仍有效', 'intentId': 'adjust-blocked-reply'}).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT points_delta FROM decisions WHERE id=?', (decision,)).fetchone() == (-3,)
        assert db.execute("SELECT delta FROM ledger WHERE decision_id=? AND kind='adjustment'", (decision,)).fetchall() == [(2,)]
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE user_id='user-b' AND body='申诉复核有了结果。'").fetchone()[0] == 1


def test_adjustment_may_increase_the_deduction_and_keeps_the_original(client):
    _, subject, _, reviewer, decision, appeal = opened_appeal(client)
    result = client.post(f'/api/v1/staff/appeals/{appeal}/decisions', headers=reviewer,
        json={'outcome': 'adjust', 'adjustedPointsDelta': -5, 'reason': '合成复核加重',
              'expectedVersion': 1, 'intentId': 'adjust-increase-01'})
    assert result.status_code == 200
    mine = client.get('/api/v1/me/reputation', headers=subject).json()
    entry = next(item for item in mine['entries'] if item['decisionId'] == decision)
    assert mine['netPoints'] == 5 and entry['pointsDelta'] == -3 and entry['effectivePointsDelta'] == -5


@pytest.mark.parametrize('points', [None, 0, 1, -3, -1.5, True, '-1', -2147483649])
def test_adjustment_rejects_invalid_targets_without_closing_appeal(client, points):
    _, subject, _, reviewer, decision, appeal = opened_appeal(client)
    response = client.post(f'/api/v1/staff/appeals/{appeal}/decisions', headers=reviewer,
        json={'outcome': 'adjust', 'adjustedPointsDelta': points, 'reason': '理由',
              'expectedVersion': 1, 'intentId': 'adjust-invalid-01'})
    assert response.status_code == 422
    mine = client.get('/api/v1/me/reputation', headers=subject).json()
    assert mine['netPoints'] == 7
    assert next(item for item in mine['entries'] if item['decisionId'] == decision)['appealState'] == 'open'


def test_concurrent_review_can_only_adjust_once(client):
    _, subject, _, reviewer, decision, appeal = opened_appeal(client)
    url = f'/api/v1/staff/appeals/{appeal}/decisions'
    def review(index):
        return client.post(url, headers=reviewer, json={'outcome': 'adjust', 'adjustedPointsDelta': -1,
            'reason': '并发复核', 'expectedVersion': 1, 'intentId': f'adjust-race-{index:02d}'})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(review, range(2)))
    assert sorted(result.status_code for result in results) == [200, 409]
    assert client.get('/api/v1/me/reputation', headers=subject).json()['netPoints'] == 9
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM ledger WHERE decision_id=? AND kind='adjustment'", (decision,)).fetchone()[0] == 1


@pytest.mark.parametrize('version', [None, {}, [], 'not-a-number', 1.5, True])
def test_invalid_review_version_returns_validation_error(client, version):
    _, _, _, reviewer, _, appeal = opened_appeal(client)
    response = client.post(f'/api/v1/staff/appeals/{appeal}/decisions', headers=reviewer,
        json={'outcome': 'adjust', 'adjustedPointsDelta': -1, 'reason': '理由',
              'expectedVersion': version, 'intentId': 'adjust-invalid-version'})
    assert response.status_code == 422


def test_staff_html_adjustment_preserves_invalid_input_and_can_submit(client):
    _, _, _, _, decision, appeal = opened_appeal(client)
    assert client.post('/login', data={'email': 's2@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/staff/moderation')
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    assert '调整扣分' in page.text
    form = {'csrf': csrf, 'outcome': 'adjust', 'adjustedPointsDelta': '0', 'reason': '保留我的理由',
            'expectedVersion': '1', 'intentId': 'adjust-html-review'}
    bad = client.post(f'/staff/appeals/{appeal}/decision', data=form)
    assert bad.status_code == 422 and '保留我的理由' in bad.text
    assert 'name="adjustedPointsDelta"' in bad.text
    assert client.post(f'/staff/appeals/{appeal}/decision', data={**form, 'adjustedPointsDelta': '-1'},
                       follow_redirects=False).status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT delta FROM ledger WHERE decision_id=? AND kind='adjustment'", (decision,)).fetchone() == (2,)
