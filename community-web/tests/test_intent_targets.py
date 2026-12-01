import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'intents.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'intent-target-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={
        'email': email, 'password': 'fixture-password',
    })
    assert response.status_code == 200, response.text
    return {'Authorization': 'Bearer ' + response.json()['token']}


def create_topic(client, author, number):
    response = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': f'合成测试主题 {number}',
        'sourceMarkdown': '原始测试内容', 'intentId': f'intent-target-create-{number}',
    })
    assert response.status_code == 200, response.text
    return response.json()['topicId']


def post_success_and_retry(client, first_url, second_url, headers, body):
    first = client.post(first_url, headers=headers, json=body)
    assert first.status_code == 200, first.text
    replay = client.post(first_url, headers=headers, json=body)
    assert replay.status_code == 200 and replay.json() == first.json()
    conflict = client.post(second_url, headers=headers, json=body)
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()['error']['code'] == 'intent_conflict'
    return first.json()


def test_reply_replay_cannot_claim_success_for_another_discussion(client):
    author = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=101').fetchone()[0]
    body = {'sourceMarkdown': '合成回复', 'intentId': 'target-reply-01'}
    post_success_and_retry(client, '/api/v1/discussions/102/replies',
                           '/api/v1/discussions/101/replies', author, body)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=101').fetchone()[0] == before


def test_revision_replay_cannot_claim_another_topic_was_revised(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    topics = [create_topic(client, author, i) for i in (1, 2)]
    for i, topic in enumerate(topics):
        response = client.post(f'/api/v1/staff/topics/{topic}/decision', headers=staff, json={
            'action': 'return', 'reason': '请补充', 'expectedVersion': 1, 'intentId': f'target-return-{i}',
        })
        assert response.status_code == 200, response.text
    body = {'sourceMarkdown': '修订内容', 'expectedVersion': 2, 'intentId': 'target-revision-01'}
    post_success_and_retry(client, f'/api/v1/discussions/{topics[0]}/revisions',
                           f'/api/v1/discussions/{topics[1]}/revisions', author, body)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state, version FROM topics WHERE id=?', (topics[1],)).fetchone() == ('needs_revision', 2)


def test_topic_review_replay_cannot_claim_another_topic_was_reviewed(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    topics = [create_topic(client, author, i) for i in (1, 2)]
    body = {'action': 'return', 'reason': '请补充', 'expectedVersion': 1, 'intentId': 'target-review-01'}
    post_success_and_retry(client, f'/api/v1/staff/topics/{topics[0]}/decision',
                           f'/api/v1/staff/topics/{topics[1]}/decision', staff, body)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state, version FROM topics WHERE id=?', (topics[1],)).fetchone() == ('pending', 1)


def test_appeal_review_replay_cannot_claim_another_appeal_was_reviewed(client):
    reporter = login(client, 'lin.an@campus.example')
    subject = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    reviewer = login(client, 's2@campus.example')
    appeals = []
    for i in (1, 2):
        reply = client.post('/api/v1/discussions/102/replies', headers=subject, json={
            'sourceMarkdown': f'合成回复 {i}', 'intentId': f'target-appeal-reply-{i}',
        })
        assert reply.status_code == 200, reply.text
        report = client.post('/api/v1/reports', headers=reporter, json={
            'topicId': 102, 'postNumber': reply.json()['postNumber'], 'ruleCode': 'abuse',
            'note': '测试', 'intentId': f'target-appeal-report-{i}',
        })
        assert report.status_code == 200, report.text
        decision = client.post('/api/v1/staff/decisions', headers=staff, json={
            'reportId': report.json()['reportId'], 'action': 'uphold', 'reason': '测试',
            'pointsDelta': -1, 'expectedVersion': 1, 'intentId': f'target-appeal-decision-{i}',
        })
        assert decision.status_code == 200, decision.text
        appeal = client.post('/api/v1/me/appeals', headers=subject, json={
            'decisionId': decision.json()['decisionId'], 'reason': '请复核',
        })
        assert appeal.status_code == 200, appeal.text
        appeals.append(appeal.json()['appealId'])
    body = {'outcome': 'reverse', 'reason': '复核', 'expectedVersion': 1, 'intentId': 'target-appeal-review'}
    post_success_and_retry(client, f'/api/v1/staff/appeals/{appeals[0]}/decisions',
                           f'/api/v1/staff/appeals/{appeals[1]}/decisions', reviewer, body)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state, version FROM appeals WHERE id=?', (appeals[1],)).fetchone() == ('open', 1)


def test_archive_event_replay_cannot_claim_another_problem_was_updated(client):
    editor = login(client, 'r@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = db.execute("SELECT COUNT(*) FROM events WHERE problem_uid='Q-B'").fetchone()[0]
    body = {'eventType': 'author_claim', 'occurredOn': '2026', 'datePrecision': 'year',
            'scope': 'overall', 'statementRef': '合成原题', 'sourceTitle': '合成来源',
            'intentId': 'target-archive-event'}
    post_success_and_retry(client, '/api/v1/staff/problems/Q-A/events',
                           '/api/v1/staff/problems/Q-B/events', editor, body)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM events WHERE problem_uid='Q-B'").fetchone()[0] == before
