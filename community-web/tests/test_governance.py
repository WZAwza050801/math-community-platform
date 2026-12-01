import json
import threading
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.errors import ApiError
from site_app.main import create_app
from site_app.writes import _review_topic, _run

PASSWORD = "fixture-password"


def login(client, email, password=PASSWORD):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_floor_evidence_tracks_recorded_version_and_legacy_is_unverified(client):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall',
            'statementRef': 'Q-A', 'sourceTitle': '合成原楼',
            'sourceHref': '/discussions/102#post-3', 'verificationStatus': 'accepted'}
    def add(**fields):
        return client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={**base, **fields})
    evidence = add(eventType='independent_review', intentId='floor-version-evidence')
    assert evidence.status_code == 200, evidence.text
    event_id = evidence.json()['eventId']
    decision = add(eventType='overall_verification', affectsOverall=True, basisEventIds=[event_id],
                   intentId='floor-version-decision')
    assert decision.status_code == 200 and decision.json()['overallStatus'] == 'verified'
    assert next(event for event in client.get('/api/v1/problems/Q-A').json()['events']
                if event['id'] == event_id)['sourceVersionState'] == 'valid'
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        binding = conn.execute('SELECT post_version FROM archive_event_floor_sources WHERE event_id = ?',
                               (event_id,)).fetchone()
        assert binding is not None
        conn.execute("UPDATE posts SET source_markdown = source_markdown || ' 更正', version = version + 1 "
                     "WHERE topic_id = 102 AND post_number = 3")
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    assert next(event for event in detail['events'] if event['id'] == decision.json()['eventId'])['basisState'] == 'unavailable'
    assert any(event['id'] == event_id and event['sourceHref'] == base['sourceHref'] for event in detail['events'])
    assert next(event for event in detail['events'] if event['id'] == event_id)['sourceVersionState'] == 'changed'
    assert '来源楼层版本已变化' in client.get('/problems/Q-A').text
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute('UPDATE posts SET version = ? WHERE topic_id = 102 AND post_number = 3', (binding[0],))
        conn.execute('DELETE FROM archive_event_floor_sources WHERE event_id = ?', (event_id,))
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    assert next(event for event in detail['events'] if event['id'] == event_id)['sourceVersionState'] == 'unverified'
    assert '来源楼层版本未记录' in client.get('/problems/Q-A').text
    retry = add(eventType='overall_verification', affectsOverall=True, basisEventIds=[event_id],
                intentId='floor-version-legacy-decision')
    assert retry.status_code == 422


def test_discussion_evidence_requires_a_specific_floor_for_overall(client):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '没有楼层的合成讨论', 'sourceHref': '/discussions/102', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
                           json={**base, 'eventType': 'independent_review', 'intentId': 'floor-unspecified-evidence'})
    assert evidence.status_code == 200
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
                           json={**base, 'eventType': 'overall_verification', 'affectsOverall': True,
                                 'basisEventIds': [evidence.json()['eventId']], 'intentId': 'floor-unspecified-decision'})
    assert decision.status_code == 422


@pytest.mark.parametrize('href', ['http://127.0.0.1:8000/discussions/102#post-3',
                                  'http://127.0.0.1:8000/%64iscussions/102#post-3'])
def test_absolute_discussion_source_cannot_bypass_floor_version_binding(client, href):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成来源', 'sourceHref': href, 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
                           json={**base, 'eventType': 'independent_review', 'intentId': 'absolute-floor-evidence'})
    assert evidence.status_code == 200
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
                           json={**base, 'eventType': 'overall_verification', 'affectsOverall': True,
                                 'basisEventIds': [evidence.json()['eventId']], 'intentId': 'absolute-floor-decision'})
    assert decision.status_code == 422


def test_overall_decisions_require_current_same_problem_evidence(client):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026-11-24', 'datePrecision': 'day', 'scope': 'overall',
            'statementRef': 'Q-A 原题', 'sourceTitle': '合成资料', 'sourceHref': '/sources/source-01'}
    def add(**fields):
        return client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={**base, **fields})
    submitted = add(eventType='formal_verification', verificationStatus='submitted', intentId='basis-formal-pending')
    assert submitted.status_code == 200
    pending_id = submitted.json()['eventId']
    claim = add(eventType='author_claim', verificationStatus='accepted', intentId='basis-accepted-claim')
    assert claim.status_code == 200
    decision = {'eventType': 'overall_verification', 'verificationStatus': 'accepted', 'affectsOverall': True}
    for index, bases in enumerate(([], [pending_id], ['E1'], ['E2'], [claim.json()['eventId']], ['DOES-NOT-EXIST'], [pending_id, pending_id])):
        denied = add(**decision, basisEventIds=bases, intentId=f'basis-invalid-{index:02d}')
        assert denied.status_code == 422, denied.text
    first = add(eventType='formal_verification', verificationStatus='accepted', intentId='basis-formal-accepted')
    assert first.status_code == 200
    first_id = first.json()['eventId']
    first_decision = add(**decision, basisEventIds=[first_id], intentId='basis-first-decision')
    assert first_decision.status_code == 200, first_decision.text
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    second = add(eventType='independent_review', verificationStatus='accepted', intentId='basis-independent-review')
    assert second.status_code == 200, second.text
    second_id = second.json()['eventId']
    second_decision = add(**decision, basisEventIds=[second_id], intentId='basis-second-decision')
    assert second_decision.status_code == 200
    detail = client.get('/api/v1/problems/Q-A').json()
    decision_event = next(event for event in detail['events'] if event['id'] == first_decision.json()['eventId'])
    assert decision_event['basisEventIds'] == [first_id] and decision_event['basisState'] == 'valid'
    assert any(event['id'] == first_id and event['sourceHref'] == '/sources/source-01' for event in detail['events'])
    for index, basis in enumerate((first_id, second_id)):
        withdrawal = {'eventType': 'retraction', 'verificationStatus': 'accepted', 'supersedesId': basis,
                      'intentId': f'basis-retraction-{index:02d}'}
        retraction = add(**withdrawal)
        assert retraction.status_code == 200, retraction.text
        detail = client.get('/api/v1/problems/Q-A').json()
        assert detail['overallStatus'] == ('verified' if index == 0 else 'pending_verification')
        card = next(item for item in client.get('/api/v1/problems').json()['items'] if item['problemUid'] == 'Q-A')
        assert card['overallStatus'] == detail['overallStatus']
        notices = client.get('/api/v1/me/notifications', headers=verifier).json()['items']
        matching = [item for item in notices if 'Q-A 的总体核验依据' in item['body']]
        assert len(matching) == (1 if index == 1 else 0)
        assert add(**withdrawal).json()['eventId'] == retraction.json()['eventId']
        assert len([item for item in client.get('/api/v1/me/notifications', headers=verifier).json()['items']
                    if 'Q-A 的总体核验依据' in item['body']]) == (1 if index == 1 else 0)
    assert any(event['id'] == first_id for event in detail['events'])
    assert any(event['supersedesId'] == first_id for event in detail['events'])


def test_legacy_or_hidden_basis_cannot_make_problem_verified(client):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成来源', 'sourceHref': '/sources/source-01'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
        **base, 'eventType': 'formal_verification', 'verificationStatus': 'accepted', 'intentId': 'basis-hidden-evidence'})
    assert evidence.status_code == 200
    evidence_id = evidence.json()['eventId']
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
        **base, 'eventType': 'overall_verification', 'verificationStatus': 'accepted', 'affectsOverall': True,
        'basisEventIds': [evidence_id], 'intentId': 'basis-hidden-decision'})
    assert decision.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute('UPDATE events SET is_public = 0 WHERE id = ?', (evidence_id,))
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    entry = next(event for event in detail['events'] if event['id'] == decision.json()['eventId'])
    assert entry['basisState'] == 'unavailable' and entry['basisEventIds'] == []
    assert evidence_id not in json.dumps(entry, ensure_ascii=False)
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute('UPDATE events SET basis_event_ids = ? WHERE id = ?', ('damaged', decision.json()['eventId']))
    damaged = client.get('/api/v1/problems/Q-A').json()
    assert damaged['overallStatus'] == 'pending_verification'
    assert next(event for event in damaged['events'] if event['id'] == decision.json()['eventId'])['basisState'] == 'unavailable'


def test_all_evidence_of_one_overall_decision_must_remain_valid(client):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成来源', 'verificationStatus': 'accepted'}
    def add(**fields):
        return client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={**base, **fields})
    first = add(eventType='formal_verification', intentId='multi-basis-first').json()['eventId']
    second = add(eventType='paper_acceptance', intentId='multi-basis-second').json()['eventId']
    decision = add(eventType='overall_verification', affectsOverall=True, basisEventIds=[first, second],
                   intentId='multi-basis-decision')
    assert decision.status_code == 200 and decision.json()['overallStatus'] == 'verified'
    withdrawn = add(eventType='retraction', supersedesId=first, intentId='multi-basis-retraction')
    assert withdrawn.status_code == 200
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    entry = next(event for event in detail['events'] if event['id'] == decision.json()['eventId'])
    assert entry['basisState'] == 'unavailable' and entry['basisEventIds'] == [first, second]


@pytest.mark.parametrize('source_href,remove', [('/sources/source-01', 'source'), ('/discussions/102#post-3', 'post')])
def test_withdrawn_internal_evidence_source_invalidates_overall(client, source_href, remove):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '可撤下合成来源', 'sourceHref': source_href, 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
        **base, 'eventType': 'independent_review', 'intentId': f'source-basis-{remove}'})
    assert evidence.status_code == 200
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
        **base, 'eventType': 'overall_verification', 'affectsOverall': True, 'basisEventIds': [evidence.json()['eventId']],
        'intentId': f'source-decision-{remove}'})
    assert decision.status_code == 200 and decision.json()['overallStatus'] == 'verified'
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        if remove == 'source':
            conn.execute("DELETE FROM sources WHERE id = 'source-01'")
        else:
            conn.execute("UPDATE posts SET state = 'withdrawn' WHERE topic_id = 102 AND post_number = 3")
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    entry = next(item for item in detail['events'] if item['id'] == decision.json()['eventId'])
    assert entry['basisState'] == 'unavailable'


def test_unsafe_or_missing_evidence_source_cannot_support_overall(client):
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '不可信来源', 'verificationStatus': 'accepted'}
    for index, href in enumerate(('javascript:alert(1)', '/sources/not-found', '/does-not-exist', '/discussions/' + '9' * 100)):
        evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
            **base, 'eventType': 'independent_review', 'sourceHref': href, 'intentId': f'unsafe-basis-{index:02d}'})
        assert evidence.status_code == 200
        decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
            **base, 'eventType': 'overall_verification', 'affectsOverall': True,
            'basisEventIds': [evidence.json()['eventId']], 'intentId': f'unsafe-decision-{index:02d}'})
        assert decision.status_code == 422
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'


def test_old_overall_decision_without_recorded_basis_stays_visible_but_pending(client):
    from site_app.db import init_db
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as conn:
        conn.execute("""INSERT INTO events (id, problem_uid, event_type, occurred_on, date_precision, scope, statement_ref,
            source_title, verification_status, affects_overall, is_public) VALUES
            ('legacy-overall', 'Q-A', 'overall_verification', '2024', 'year', 'overall', 'Q-A',
             '历史核验来源', 'accepted', 1, 1)""")
        conn.execute('ALTER TABLE events DROP COLUMN basis_event_ids')
        conn.execute('ALTER TABLE archive_editor_events DROP COLUMN basis_event_ids')
    init_db(path)
    init_db(path)
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    entry = next(event for event in detail['events'] if event['id'] == 'legacy-overall')
    assert entry['sourceTitle'] == '历史核验来源' and entry['basisState'] == 'not_recorded'


def test_overall_evidence_scope_permissions_and_list_status(client):
    verifier = login(client, "r@campus.example")
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE users SET roles = ? WHERE handle = ?", ('["archive_editor"]', 'lin-an'))
    editor = login(client, "lin.an@campus.example")
    base = {"occurredOn": "2026-11-24", "datePrecision": "day", "scope": "overall",
            "statementRef": "Q-A 原题", "sourceTitle": "合成来源", "sourceHref": "/sources/source-01"}
    def record(headers, **fields):
        return client.post('/api/v1/staff/problems/Q-A/events', headers=headers, json={**base, **fields})
    def statuses():
        detail = client.get('/api/v1/problems/Q-A').json()
        listing = client.get('/api/v1/problems').json()['items']
        card = next(item for item in listing if item['problemUid'] == 'Q-A')
        return detail, card

    claim = record(editor, eventType='author_claim', intentId='scope-author-claim')
    assert claim.status_code == 200, claim.text
    claim_event = next(event for event in statuses()[0]['events'] if event['id'] == claim.json()['eventId'])
    assert claim_event['verificationStatus'] == 'submitted'
    assert statuses()[0]['overallStatus'] == 'pending_verification'
    for index, fields in enumerate((
        {'occurredOn': '2026-13', 'datePrecision': 'month'},
        {'occurredOn': '2026-02-30', 'datePrecision': 'day'},
        {'occurredOn': '2026-01-01', 'datePrecision': 'year'},
        {'scope': 'unspecified'},
        {'statementRef': ''},
    )):
        rejected = record(editor, eventType='author_claim', intentId=f'scope-invalid-{index:02d}', **fields)
        assert rejected.status_code == 422
    for kind in ('author_claim', 'formal_verification'):
        rejected = record(verifier, eventType=kind, affectsOverall=True, intentId=f'scope-not-overall-{kind}')
        assert rejected.status_code == 422
    missing_target = record(editor, eventType='retraction', intentId='scope-retract-missing')
    assert missing_target.status_code == 422

    evidence = record(verifier, eventType='formal_verification', verificationStatus='accepted', intentId='scope-proof-evidence')
    assert evidence.status_code == 200
    overall = record(verifier, eventType='overall_verification', verificationStatus='accepted', affectsOverall=True,
                     basisEventIds=[evidence.json()['eventId']], intentId='scope-verify-overall')
    assert overall.status_code == 200, overall.text
    detail, card = statuses()
    assert detail['overallStatus'] == card['overallStatus'] == 'verified'
    assert detail['overallStatusLabel'] == card['overallStatusLabel']
    original_id = overall.json()['eventId']
    for kind in ('retraction', 'formal_verification', 'author_claim'):
        forbidden = record(editor, eventType=kind, supersedesId=original_id, intentId=f'scope-unauthorized-{kind}')
        assert forbidden.status_code == 403
    assert statuses()[0]['overallStatus'] == statuses()[1]['overallStatus'] == 'verified'
    withdrawal = record(verifier, eventType='retraction', affectsOverall=True,
                        supersedesId=original_id, intentId='scope-valid-withdrawal')
    assert withdrawal.status_code == 200, withdrawal.text
    detail, card = statuses()
    assert detail['overallStatus'] == card['overallStatus'] == 'pending_verification'
    assert any(event['id'] == original_id for event in detail['events'])
    assert any(event['supersedesId'] == original_id for event in detail['events'])


def test_posting_restrictions_remain_independent_after_appeals(client):
    subject = login(client, "qiao.bei@outside.example")
    reporter = login(client, "lin.an@campus.example")
    staff = login(client, "s1@campus.example")
    reviewer = login(client, "s2@campus.example")
    topic_body = {"communityId": "number-theory", "title": "待修订讨论", "sourceMarkdown": "初稿", "intentId": "limit-topic-before"}
    topic = client.post("/api/v1/discussions", headers=subject, json=topic_body).json()
    assert client.post(f"/api/v1/staff/topics/{topic['topicId']}/decision", headers=staff,
                       json={"action": "return", "reason": "请补充", "expectedVersion": 1, "intentId": "limit-return-before"}).status_code == 200
    reply_body = {"sourceMarkdown": "限制之前的回复", "intentId": "limit-reply-before"}
    first_reply = client.post("/api/v1/discussions/102/replies", headers=subject, json=reply_body)
    assert first_reply.status_code == 200

    decisions = []
    for number in (2, 4):
        report = client.post("/api/v1/reports", headers=reporter, json={
            "topicId": 102, "postNumber": number, "ruleCode": "abuse", "note": "合成测试",
            "intentId": f"limit-report-{number:02d}"})
        assert report.status_code == 200, report.text
        decision = client.post("/api/v1/staff/decisions", headers=staff, json={
            "reportId": report.json()["reportId"], "action": "uphold", "reason": "测试限制", "pointsDelta": -1,
            "restrictionKind": "posting", "expectedVersion": 1, "intentId": f"limit-decision-{number:02d}"})
        assert decision.status_code == 200, decision.text
        decisions.append(decision.json()["decisionId"])

    replay = client.post("/api/v1/discussions/102/replies", headers=subject, json=reply_body)
    assert replay.status_code == 200 and replay.json() == first_reply.json()
    attempts = [
        ("/api/v1/discussions", {**topic_body, "intentId": "limit-topic-denied"}),
        ("/api/v1/discussions/102/replies", {**reply_body, "intentId": "limit-reply-denied"}),
        (f"/api/v1/discussions/{topic['topicId']}/revisions", {"sourceMarkdown": "补充假设", "expectedVersion": 2, "intentId": "limit-revise-denied"}),
    ]
    for path, body in attempts:
        denied = client.post(path, headers=subject, json=body)
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "posting_restricted"
    assert client.get("/api/v1/discussions/102", headers=subject).status_code == 200
    assert client.post("/api/v1/reports", headers=subject, json={"topicId": 102, "postNumber": 3,
        "ruleCode": "abuse", "note": "限制期间仍可举报", "intentId": "limit-subject-report"}).status_code == 200

    for index, decision_id in enumerate(decisions):
        appeal = client.post("/api/v1/me/appeals", headers=subject, json={"decisionId": decision_id, "reason": "请独立复核"})
        assert appeal.status_code == 200
        review = client.post(f"/api/v1/staff/appeals/{appeal.json()['appealId']}/decisions", headers=reviewer,
                             json={"outcome": "reverse", "reason": "撤销此项", "expectedVersion": 1,
                                   "intentId": f"limit-reverse-{index:02d}"})
        assert review.status_code == 200
        if index == 0:
            assert client.post(attempts[1][0], headers=subject, json=attempts[1][1]).status_code == 403
    for path, body in attempts:
        assert client.post(path, headers=subject, json=body).status_code == 200
    reputation = client.get("/api/v1/me/reputation", headers=subject).json()
    assert all(not item["restrictionActive"] for item in reputation["entries"] if item["decisionId"] in decisions)
    assert reputation["netPoints"] == 10


def test_posting_restriction_expiry_and_validation(client):
    from datetime import datetime, timedelta, timezone

    subject = login(client, "qiao.bei@outside.example")
    reporter = login(client, "lin.an@campus.example")
    staff = login(client, "s1@campus.example")
    report = client.post("/api/v1/reports", headers=reporter, json={"topicId": 102, "postNumber": 2,
        "ruleCode": "abuse", "note": "合成测试", "intentId": "limit-expire-report"}).json()
    base = {"reportId": report["reportId"], "action": "uphold", "reason": "合成期限", "pointsDelta": -1,
            "expectedVersion": 1, "intentId": "limit-expire-decision", "restrictionKind": "posting"}
    for override in ({"expiresAt": "bad"}, {"expiresAt": "2000-01-01T00:00:00Z"},
                     {"restrictionKind": "unknown"}, {"restrictionKind": ["posting"]},
                     {"action": "close"}, {"restrictionKind": None, "expiresAt": "2099-01-01T00:00:00Z"}):
        rejected = client.post("/api/v1/staff/decisions", headers=staff, json={**base, **override})
        assert rejected.status_code == 422, rejected.text
    expires = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    decision = client.post("/api/v1/staff/decisions", headers=staff, json={**base, "expiresAt": expires})
    assert decision.status_code == 200, decision.text
    entry = client.get("/api/v1/me/reputation", headers=subject).json()["entries"][0]
    assert entry["expiresAt"] == expires and entry["restrictionActive"] is True
    attempt = {"sourceMarkdown": "到期后回复", "intentId": "limit-expire-reply"}
    assert client.post("/api/v1/discussions/102/replies", headers=subject, json=attempt).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE decisions SET expires_at = ? WHERE id = ?", ("2000-01-01T00:00:00Z", decision.json()["decisionId"]))
    assert client.post("/api/v1/discussions/102/replies", headers=subject, json=attempt).status_code == 200
    entry = client.get("/api/v1/me/reputation", headers=subject).json()["entries"][0]
    assert entry["restrictionActive"] is False


def test_legacy_recorded_only_posting_restriction_does_not_activate(client):
    subject = login(client, "qiao.bei@outside.example")
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        subject_id = conn.execute("SELECT forum_user_id FROM users WHERE handle = 'qiao-bei'").fetchone()[0]
        conn.execute("""INSERT INTO decisions (id, subject_user_id, actor_id, rule_code, reason, points_delta,
            action, version, appeal_state, restriction_kind, created_at, intent_id)
            VALUES ('legacy-record-only', ?, 'legacy-staff', 'abuse', '以前仅记录', -1,
                    'uphold', 1, 'none', 'posting', '2026-01-01T00:00:00Z', 'legacy-intent')""", (subject_id,))
    reply = client.post("/api/v1/discussions/102/replies", headers=subject,
                        json={"sourceMarkdown": "旧记录不应突然限制", "intentId": "legacy-limit-reply"})
    assert reply.status_code == 200
    entry = next(item for item in client.get("/api/v1/me/reputation", headers=subject).json()["entries"]
                 if item["decisionId"] == "legacy-record-only")
    assert entry["restrictionActive"] is False and entry["restrictionEnforced"] is False


def test_legacy_restriction_schema_migration_is_idempotent(tmp_path):
    from site_app.db import init_db

    path = tmp_path / "legacy-restriction.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE decisions (id TEXT PRIMARY KEY, restriction_kind TEXT)")
        conn.execute("INSERT INTO decisions VALUES ('legacy', 'posting')")
    init_db(path)
    init_db(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT restriction_kind, restriction_enabled FROM decisions WHERE id = 'legacy'").fetchone() == ("posting", 0)


def test_w16_register_verify_and_unverified_cannot_post(client):
    created = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.student@campus.example",
            "handle": "new-student",
            "nickname": "新生",
            "password": "mailbox-pass",
        },
    )
    assert created.status_code == 200
    outside = client.post(
        "/api/v1/auth/register",
        json={
            "email": "guest.writer@outside.example",
            "handle": "guest-writer",
            "nickname": "校外",
            "password": "mailbox-pass",
        },
    )
    assert outside.status_code == 200
    mailbox = client.get("/api/v1/demo/mailbox").json()["items"]
    tokens = {item["email"]: item["token"] for item in mailbox if item["purpose"] == "verify" and not item["consumed"]}
    assert client.post("/api/v1/auth/verify", json={"token": tokens["new.student@campus.example"]}).status_code == 200
    assert client.post("/api/v1/auth/verify", json={"token": tokens["guest.writer@outside.example"]}).status_code == 200
    unverified = login(client, "wei.wei@campus.example")
    denied = client.post(
        "/api/v1/discussions",
        headers=unverified,
        json={
            "communityId": "number-theory",
            "title": "未验证的证明",
            "sourceMarkdown": "还不能发。",
            "intentId": "unverified-01",
        },
    )
    assert denied.status_code == 403


def test_w18_w19_proof_review_and_retry(client):
    author = login(client, "lin.an@campus.example")
    payload = {
        "communityId": "number-theory",
        "title": "我公开讲解的一个证明尝试",
        "sourceMarkdown": "证明草稿 $$a^2+b^2=c^2$$",
        "problemUid": "Q-A",
        "intentId": "proof-intent-01",
    }
    first = client.post("/api/v1/discussions", headers=author, json=payload)
    second = client.post("/api/v1/discussions", headers=author, json=payload)
    assert first.status_code == 200
    assert first.json()["state"] == "pending"
    assert second.json()["topicId"] == first.json()["topicId"]
    topic_id = first.json()["topicId"]
    assert client.get(f"/api/v1/discussions/{topic_id}").status_code == 404
    staff = login(client, "s1@campus.example")
    returned = client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=staff,
        json={"action": "return", "reason": "请补上紧性假设用在哪一步。", "expectedVersion": 1, "intentId": "return-intent-01"},
    )
    assert returned.json()["state"] == "needs_revision"
    mine = client.get("/api/v1/me/posts", headers=author).json()
    assert any(item["reviewReason"] == "请补上紧性假设用在哪一步。" for item in mine["topics"])
    revised = client.post(
        f"/api/v1/discussions/{topic_id}/revisions",
        headers=author,
        json={"sourceMarkdown": "修订后的证明，紧性假设用于取极限。", "expectedVersion": 2, "intentId": "revise-intent-01"},
    )
    assert revised.json()["state"] == "pending"
    version = revised.json()["version"]
    other = login(client, "s2@campus.example")
    approved = client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=staff,
        json={"action": "approve", "reason": "可以公开讨论", "expectedVersion": version, "intentId": "approve-intent-01"},
    )
    conflict = client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=other,
        json={"action": "approve", "reason": "我也通过", "expectedVersion": version, "intentId": "approve-intent-02"},
    )
    assert approved.json()["state"] == "published"
    assert conflict.status_code == 409
    public = client.get(f"/api/v1/discussions/{topic_id}")
    assert public.status_code == 200
    assert "紧性假设用于取极限" in public.text


def test_w36_submission_status_is_private_and_reflects_review(client):
    author = login(client, "lin.an@campus.example")
    intent_id = "status-topic-01"
    before = client.get(
        f"/api/v1/me/submissions/topic/{intent_id}", headers=author
    )
    assert before.status_code == 200
    assert before.json() == {"found": False}

    created = client.post(
        "/api/v1/discussions",
        headers=author,
        json={
            "communityId": "number-theory",
            "title": "状态查询合成测试",
            "sourceMarkdown": "提交正文不可从状态接口读回。",
            "intentId": intent_id,
        },
    )
    topic_id = created.json()["topicId"]
    pending = client.get(
        f"/api/v1/me/submissions/topic/{intent_id}", headers=author
    )
    assert pending.status_code == 200
    assert pending.json() == {
        "found": True,
        "kind": "topic",
        "topicId": topic_id,
        "postNumber": 1,
        "state": "pending",
        "version": 1,
        "submissionId": f"topic-{topic_id}",
    }
    assert pending.headers["cache-control"] == "private, no-store"
    assert "title" not in pending.json()
    assert "sourceMarkdown" not in pending.json()
    invalid_kind = client.get(
        f"/api/v1/me/submissions/unknown/{intent_id}", headers=author
    )
    assert invalid_kind.status_code == 422

    other = login(client, "qiao.bei@outside.example")
    hidden = client.get(
        f"/api/v1/me/submissions/topic/{intent_id}", headers=other
    )
    assert hidden.status_code == 200
    assert hidden.json() == {"found": False}
    client.cookies.clear()
    assert client.get(f"/api/v1/me/submissions/topic/{intent_id}").status_code == 401

    staff = login(client, "s1@campus.example")
    client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=staff,
        json={
            "action": "approve",
            "reason": "合成状态测试通过",
            "expectedVersion": 1,
            "intentId": "status-approve-01",
        },
    )
    published = client.get(
        f"/api/v1/me/submissions/topic/{intent_id}", headers=author
    ).json()
    assert published["state"] == "published"
    assert published["version"] == 2


def test_report_submission_status_is_private_and_only_confirms_receipt(client):
    reporter = login(client, "lin.an@campus.example")
    path = "/api/v1/me/submissions/report/report-recovery-01"
    assert client.get(path, headers=reporter).json() == {"found": False}
    response = client.post("/api/v1/reports", headers=reporter, json={
        "topicId": 102, "postNumber": 2, "ruleCode": "abuse",
        "note": "仅举报人本人填写的私密说明", "intentId": "report-recovery-01",
    })
    assert response.status_code == 200
    status = client.get(path, headers=reporter)
    assert status.headers["cache-control"] == "private, no-store"
    assert status.json() == {
        "found": True, "kind": "report", "reportId": response.json()["reportId"]
    }
    other = login(client, "qiao.bei@outside.example")
    assert client.get(path, headers=other).json() == {"found": False}
    client.cookies.clear()
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("action,points", [("close", 0), ("uphold", -1)])
def test_my_reports_exposes_only_own_generic_processing_status(client, action, points):
    reporter = login(client, "lin.an@campus.example")
    other = login(client, "qiao.bei@outside.example")
    staff = login(client, "s1@campus.example")
    created = client.post("/api/v1/reports", headers=reporter, json={
        "topicId": 102, "postNumber": 2, "ruleCode": "abuse", "note": "仅站务可看的备注", "intentId": "l118-report-01"})
    assert created.status_code == 200
    report_id = created.json()["reportId"]
    response = client.get("/api/v1/me/reports", headers=reporter)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json() == {"items": [{"reportId": report_id, "topicId": 102, "postNumber": 2, "status": "processing"}]}
    assert "备注" not in response.text and "abuse" not in response.text
    assert client.get("/api/v1/me/reports", headers=other).json() == {"items": []}
    decision = client.post("/api/v1/staff/decisions", headers=staff, json={"reportId": report_id,
        "action": action, "pointsDelta": points, "reason": "站务私密理由", "expectedVersion": 1, "intentId": "l118-decision-01"})
    assert decision.status_code == 200, decision.text
    retry = client.post("/api/v1/staff/decisions", headers=staff, json={"reportId": report_id,
        "action": action, "pointsDelta": points, "reason": "站务私密理由", "expectedVersion": 1, "intentId": "l118-decision-01"})
    assert retry.status_code == 200
    notices = client.get("/api/v1/me/notifications", headers=reporter).json()["items"]
    relevant = [item for item in notices if report_id in item["body"]]
    assert len(relevant) == 1
    assert relevant[0]["body"] == f"你的举报 {report_id} 已处理，请在我的举报中查看。"
    assert relevant[0]["topicId"] is None and relevant[0]["postNumber"] is None
    assert "私密" not in relevant[0]["body"] and action not in relevant[0]["body"]
    other_notices = client.get("/api/v1/me/notifications", headers=other).json()["items"]
    assert not any(report_id in item["body"] for item in other_notices)
    result = client.get("/api/v1/me/reports", headers=reporter)
    assert result.json()["items"][0]["status"] == "processed"
    assert "站务私密理由" not in result.text and action not in result.text
    client.cookies.clear()
    unauthenticated = client.get("/api/v1/me/reports")
    assert unauthenticated.status_code == 401
    assert unauthenticated.headers["cache-control"] == "private, no-store"


def test_report_completion_does_not_notify_a_closed_reporter(client):
    reporter = login(client, "lin.an@campus.example")
    staff = login(client, "s1@campus.example")
    submitted = client.post("/api/v1/reports", headers=reporter, json={"topicId": 102, "postNumber": 2,
        "ruleCode": "abuse", "note": "合成举报", "intentId": "l119-closed-report"})
    assert submitted.status_code == 200
    report_id = submitted.json()["reportId"]
    closed = client.post("/api/v1/account/closure", headers=reporter, json={"email": "lin.an@campus.example",
        "password": "fixture-password", "confirmation": "注销社区账号", "intentId": "l119-closed-user"})
    assert closed.status_code == 200
    decided = client.post("/api/v1/staff/decisions", headers=staff, json={"reportId": report_id, "action": "close",
        "reason": "合成决定", "expectedVersion": 1, "intentId": "l119-closed-decision"})
    assert decided.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM notifications WHERE body LIKE ?", (f"%{report_id}%",)).fetchone()[0] == 0


def test_failed_reporter_notification_rolls_back_the_decision(client, monkeypatch):
    from site_app import writes
    reporter = login(client, "lin.an@campus.example")
    staff = login(client, "s1@campus.example")
    submitted = client.post("/api/v1/reports", headers=reporter, json={"topicId":102,"postNumber":2,
        "ruleCode":"abuse","note":"合成举报","intentId":"l119-atomic-report"})
    report_id = submitted.json()["reportId"]
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        before = conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
    original = writes._notify
    def fail_reporter(conn, user_id, body, topic_id, post_number):
        if body.startswith("你的举报 "):
            raise RuntimeError("synthetic notification failure")
        return original(conn, user_id, body, topic_id, post_number)
    monkeypatch.setattr(writes, "_notify", fail_reporter)
    with pytest.raises(RuntimeError, match="synthetic notification failure"):
        client.post("/api/v1/staff/decisions", headers=staff, json={"reportId":report_id,"action":"uphold",
            "pointsDelta":-1,"reason":"合成决定","expectedVersion":1,"intentId":"l119-atomic-decision"})
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT state FROM reports WHERE id = ?", (report_id,)).fetchone()[0] == "open"
        assert conn.execute("SELECT COUNT(*) FROM decisions WHERE report_id = ?", (report_id,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == before


def test_report_rejects_nonpublic_topic_or_community(client):
    reporter = login(client, 'lin.an@campus.example')
    db_path = client.app.state.settings.db_path
    for index, (topic_state, topic_visibility, community_visibility, post_state) in enumerate([
        ('withdrawn', 'public', 'public', 'published'),
        ('published', 'private', 'public', 'published'),
        ('published', 'public', 'private', 'published'),
        ('published', 'public', 'public', 'withdrawn'),
    ]):
        with sqlite3.connect(db_path) as conn:
            conn.execute('UPDATE topics SET state = ?, visibility = ? WHERE id = 102', (topic_state, topic_visibility))
            conn.execute('UPDATE communities SET visibility = ? WHERE id = (SELECT community_id FROM topics WHERE id = 102)', (community_visibility,))
            conn.execute('UPDATE posts SET state = ? WHERE topic_id = 102 AND post_number = 2', (post_state,))
            conn.commit()
        response = client.post('/api/v1/reports', headers=reporter, json={
            'topicId': 102, 'postNumber': 2, 'ruleCode': 'abuse', 'note': '合成举报', 'intentId': f'private-target-{index}'
        })
        assert response.status_code == 422
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM reports WHERE intent_id LIKE 'private-target-%'").fetchone()[0] == 0


def test_w36_reply_submission_status(client):
    author = login(client, "qiao.bei@outside.example")
    intent_id = "status-reply-01"
    created = client.post(
        "/api/v1/discussions/102/replies",
        headers=author,
        json={"sourceMarkdown": "合成回复状态查询。", "intentId": intent_id},
    )
    assert created.status_code == 200
    status = client.get(
        f"/api/v1/me/submissions/reply/{intent_id}", headers=author
    )
    assert status.status_code == 200
    assert status.json() == {
        "found": True,
        "kind": "reply",
        "topicId": 102,
        "postNumber": created.json()["postNumber"],
        "state": "published",
        "version": 1,
        "submissionId": created.json()["submissionId"],
    }


def test_w37_revision_submission_status_is_private_and_current(client):
    author = login(client, "lin.an@campus.example")
    created = client.post(
        "/api/v1/discussions",
        headers=author,
        json={
            "communityId": "number-theory",
            "title": "退回修订状态测试",
            "sourceMarkdown": "初稿。",
            "intentId": "revision-topic-01",
        },
    )
    topic_id = created.json()["topicId"]
    staff = login(client, "s1@campus.example")
    client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=staff,
        json={
            "action": "return",
            "reason": "请补充关键假设。",
            "expectedVersion": 1,
            "intentId": "revision-return-01",
        },
    )
    intent_id = "revision-submit-01"
    revised = client.post(
        f"/api/v1/discussions/{topic_id}/revisions",
        headers=author,
        json={
            "sourceMarkdown": "补充假设后的修订稿。",
            "expectedVersion": 2,
            "intentId": intent_id,
        },
    )
    assert revised.status_code == 200
    status = client.get(
        f"/api/v1/me/submissions/revision/{intent_id}", headers=author
    )
    assert status.status_code == 200
    assert status.json() == {
        "found": True,
        "kind": "revision",
        "topicId": topic_id,
        "postNumber": 1,
        "state": "pending",
        "version": 3,
        "submissionId": f"topic-{topic_id}",
    }
    assert status.headers["cache-control"] == "private, no-store"
    assert "sourceMarkdown" not in status.json()

    other = login(client, "qiao.bei@outside.example")
    hidden = client.get(
        f"/api/v1/me/submissions/revision/{intent_id}", headers=other
    )
    assert hidden.json() == {"found": False}
    assert client.get(
        "/api/v1/me/submissions/revision/revision-unknown-01", headers=author
    ).json() == {"found": False}

    approved = client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=staff,
        json={
            "action": "approve",
            "reason": "修订可公开。",
            "expectedVersion": 3,
            "intentId": "revision-approve-01",
        },
    )
    assert approved.json()["state"] == "published"
    current = client.get(
        f"/api/v1/me/submissions/revision/{intent_id}", headers=author
    ).json()
    assert current["state"] == "published"
    assert current["version"] == 4


def test_w38_my_posts_returns_only_the_authors_returned_draft_body(client):
    author = login(client, "lin.an@campus.example")
    created = client.post(
        "/api/v1/discussions",
        headers=author,
        json={
            "communityId": "number-theory",
            "title": "我的退回稿正文",
            "sourceMarkdown": "这是只给作者修订的正文。",
            "intentId": "my-post-source-01",
        },
    )
    topic_id = created.json()["topicId"]
    staff = login(client, "s1@campus.example")
    client.post(
        f"/api/v1/staff/topics/{topic_id}/decision",
        headers=staff,
        json={
            "action": "return",
            "reason": "请补上引理的适用条件。",
            "expectedVersion": 1,
            "intentId": "my-post-return-01",
        },
    )

    mine = client.get("/api/v1/me/posts", headers=author)
    assert mine.status_code == 200
    assert mine.headers["cache-control"] == "private, no-store"
    topic = next(item for item in mine.json()["topics"] if item["topicId"] == topic_id)
    assert topic["state"] == "needs_revision"
    assert topic["reviewReason"] == "请补上引理的适用条件。"
    assert topic["sourceMarkdown"] == "这是只给作者修订的正文。"

    other = login(client, "qiao.bei@outside.example")
    other_posts = client.get("/api/v1/me/posts", headers=other)
    assert all(item["topicId"] != topic_id for item in other_posts.json()["topics"])
    assert "这是只给作者修订的正文。" not in other_posts.text


def test_w39_my_replies_use_shared_ids_and_remain_private(client):
    author = login(client, "lin.an@campus.example")
    created = client.post(
        "/api/v1/discussions/102/replies",
        headers=author,
        json={
            "sourceMarkdown": "本人回复保留公式 $$x^2+y^2$$。",
            "intentId": "my-reply-01",
        },
    )
    assert created.status_code == 200, created.text
    post_number = created.json()["postNumber"]

    mine = client.get("/api/v1/me/posts", headers=author)
    assert mine.headers["cache-control"] == "private, no-store"
    reply = next(
        item for item in mine.json()["replies"]
        if item["topicId"] == 102 and item["postNumber"] == post_number
    )
    assert reply["topicId"] == 102
    assert reply["postNumber"] == post_number
    assert reply["state"] == created.json()["state"]
    assert reply["sourceMarkdown"] == "本人回复保留公式 $$x^2+y^2$$。"
    assert reply["topicTitle"]
    assert "topic_id" not in reply

    other = login(client, "qiao.bei@outside.example")
    hidden = client.get("/api/v1/me/posts", headers=other)
    assert all(
        item["postNumber"] != post_number or item["topicId"] != 102
        for item in hidden.json()["replies"]
    )
    assert "本人回复保留公式 $$x^2+y^2$$。" not in hidden.text


def test_w20_quote_and_like(client):
    author = login(client, "qiao.bei@outside.example")
    body = {
        "sourceMarkdown": "这一步是否还需要紧性假设？",
        "quoteRef": {"topicId": 102, "postNumber": 3, "excerpt": "仍需紧性假设"},
        "intentId": "quote-intent-01",
    }
    created = client.post("/api/v1/discussions/102/replies", headers=author, json=body)
    assert created.status_code == 200, created.text
    assert created.json()["state"] == "published"
    again = client.post("/api/v1/discussions/102/replies", headers=author, json=body)
    assert again.json()["postNumber"] == created.json()["postNumber"]
    detail = client.get("/api/v1/discussions/102").json()
    quoted = [post for post in detail["posts"] if post["postNumber"] == created.json()["postNumber"]][0]
    assert quoted["quoteRef"]["postNumber"] == 3
    assert quoted["quoteRef"]["excerpt"] == "仍需紧性假设"
    liked = client.post("/api/v1/discussions/102/posts/3/like", headers=author, json={"desired": True})
    repeat = client.post("/api/v1/discussions/102/posts/3/like", headers=author, json={"desired": True})
    assert liked.json()["likeCount"] == 1
    assert repeat.json()["likeCount"] == 1
    pending = client.post(
        "/api/v1/discussions/105/replies",
        headers=author,
        json={"sourceMarkdown": "这条回复需要先审。", "intentId": "premod-reply-01"},
    )
    assert pending.json()["state"] == "pending"
    assert "这条回复需要先审" not in client.get("/api/v1/discussions/105").text


def test_w23_w26_report_appeal_and_privacy(client):
    reporter = login(client, "lin.an@campus.example")
    reported = client.post(
        "/api/v1/reports",
        headers=reporter,
        json={
            "topicId": 102,
            "postNumber": 2,
            "ruleCode": "abuse",
            "note": "这是行为问题，不是数学反驳。",
            "intentId": "report-intent-01",
        },
    )
    assert reported.json()["pointsChanged"] is False
    subject = login(client, "qiao.bei@outside.example")
    before = client.get("/api/v1/me/reputation", headers=subject)
    assert before.headers["cache-control"] == "private, no-store"
    assert before.json()["netPoints"] == 10
    staff = login(client, "s1@campus.example")
    decision_body = {
        "reportId": reported.json()["reportId"],
        "action": "uphold",
        "pointsDelta": -3,
        "reason": "测试扣分理由-风评",
        "expectedVersion": 1,
        "restrictionKind": "posting",
        "intentId": "decide-intent-01",
    }
    decision = client.post("/api/v1/staff/decisions", headers=staff, json=decision_body)
    replay = client.post("/api/v1/staff/decisions", headers=staff, json=decision_body)
    assert decision.status_code == 200, decision.text
    assert decision.json()["pointsDelta"] == -3
    assert replay.json()["decisionId"] == decision.json()["decisionId"]
    assert client.get("/api/v1/me/reputation", headers=subject).json()["netPoints"] == 7
    appeal_body = {"decisionId": decision.json()["decisionId"], "reason": "我需要另一位站务复核。"}
    appeal = client.post("/api/v1/me/appeals", headers=subject, json=appeal_body)
    duplicate = client.post(
        "/api/v1/me/appeals",
        headers=subject,
        json={"decisionId": decision.json()["decisionId"], "reason": "再写一次也不该新开。"},
    )
    assert appeal.json()["appealId"] == duplicate.json()["appealId"]
    blocked = client.post(
        f"/api/v1/staff/appeals/{appeal.json()['appealId']}/decisions",
        headers=staff,
        json={"outcome": "reverse", "reason": "原处理人不能复核", "expectedVersion": 1, "intentId": "bad-appeal-01"},
    )
    assert blocked.status_code == 403
    reviewer = login(client, "s2@campus.example")
    reversed_decision = client.post(
        f"/api/v1/staff/appeals/{appeal.json()['appealId']}/decisions",
        headers=reviewer,
        json={"outcome": "reverse", "reason": "撤销这一笔扣分。", "expectedVersion": 1, "intentId": "reverse-intent-01"},
    )
    assert reversed_decision.status_code == 200, reversed_decision.text
    assert client.get("/api/v1/me/reputation", headers=subject).json()["netPoints"] == 10
    second_reverse = client.post(
        f"/api/v1/staff/appeals/{appeal.json()['appealId']}/decisions",
        headers=reviewer,
        json={"outcome": "reverse", "reason": "再撤销一次也不该加分。", "expectedVersion": 1, "intentId": "reverse-intent-02"},
    )
    assert second_reverse.status_code == 409
    assert client.get("/api/v1/me/reputation", headers=subject).json()["netPoints"] == 10
    second_report = client.post(
        "/api/v1/reports",
        headers=reporter,
        json={
            "topicId": 102,
            "postNumber": 4,
            "ruleCode": "spam",
            "note": "另一条仍生效的限制。",
            "intentId": "report-intent-02",
        },
    )
    second = client.post(
        "/api/v1/staff/decisions",
        headers=staff,
        json={
            "reportId": second_report.json()["reportId"],
            "action": "uphold",
            "pointsDelta": -3,
            "reason": "第二条限制仍然有效",
            "expectedVersion": 1,
            "restrictionKind": "posting",
            "intentId": "decide-intent-02",
        },
    )
    assert second.status_code == 200, second.text
    reputation = client.get("/api/v1/me/reputation", headers=subject).json()
    assert reputation["netPoints"] == 7
    assert reputation["publicTrustLevel"] == "观察"
    assert any(item["reason"] == "第二条限制仍然有效" for item in reputation["entries"])
    public = client.get("/api/v1/users/qiao-bei")
    assert public.status_code == 200
    assert "测试扣分理由-风评" not in public.text
    assert "PRIVATE-FIXTURE-ONLY" not in public.text
    assert "netPoints" not in public.text
    assert public.json()["publicTrustLevel"] == "观察"


@pytest.mark.parametrize('action,independent', [('withdraw', False), ('withdraw', True), ('remove_source', False)])
def test_news_source_loss_notifies_archive_editors_only_when_overall_changes(client, action, independent):
    verifier = login(client, 'r@campus.example')
    editor = login(client, 'e@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成报道', 'sourceHref': '/news/news-demo-01', 'verificationStatus': 'accepted'}
    def add(**fields):
        response = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={**base, **fields})
        assert response.status_code == 200, response.text
        return response.json()['eventId']
    basis = add(eventType='independent_review', intentId='news-source-evidence')
    add(eventType='overall_verification', affectsOverall=True, basisEventIds=[basis], intentId='news-source-decision')
    if independent:
        other = add(eventType='formal_verification', sourceHref='/sources/source-01', intentId='news-source-alternate')
        add(eventType='overall_verification', affectsOverall=True, basisEventIds=[other], intentId='news-alternate-decision')
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        version = conn.execute("SELECT version FROM news WHERE id = 'news-demo-01'").fetchone()[0]
    if action == 'withdraw':
        url = '/api/v1/staff/news/news-demo-01/withdraw'
        data = {'expectedVersion': version}
    else:
        url = '/api/v1/staff/news/news-demo-01'
        data = {'expectedVersion': version, 'title': '修改报道', 'summary': '摘要', 'body': '正文', 'sourceName': ''}
    response = client.post(url, headers=editor, json=data)
    assert response.status_code == 200, response.text
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == ('verified' if independent else 'pending_verification')
    notices = lambda: [item for item in client.get('/api/v1/me/notifications', headers=verifier).json()['items']
                       if 'Q-A 的总体核验依据' in item['body']]
    assert len(notices()) == (0 if independent else 1)
    assert client.post(url, headers=editor, json=data).status_code == 409
    assert len(notices()) == (0 if independent else 1)


def test_news_source_withdrawal_rolls_back_if_archive_notification_fails(client, monkeypatch):
    import site_app.writes as writes

    verifier = login(client, 'r@campus.example')
    editor = login(client, 'e@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成报道', 'sourceHref': '/news/news-demo-01', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
        **base, 'eventType': 'independent_review', 'intentId': 'news-rollback-evidence'}).json()['eventId']
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier, json={
        **base, 'eventType': 'overall_verification', 'affectsOverall': True,
        'basisEventIds': [evidence], 'intentId': 'news-rollback-decision'})
    assert decision.status_code == 200 and decision.json()['overallStatus'] == 'verified'
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        version = conn.execute("SELECT version FROM news WHERE id = 'news-demo-01'").fetchone()[0]
    def fail_notification(*args):
        raise RuntimeError('notification unavailable')
    monkeypatch.setattr(writes, '_notify_archive_change', fail_notification)
    with pytest.raises(RuntimeError, match='notification unavailable'):
        client.post('/api/v1/staff/news/news-demo-01/withdraw', headers=editor, json={'expectedVersion': version})
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    assert client.get('/news/news-demo-01').status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT version FROM news WHERE id = 'news-demo-01'").fetchone()[0] == version


def test_w27_news_editor(client):
    editor = login(client, "e@campus.example")
    created = client.post(
        "/api/v1/staff/news",
        headers=editor,
        json={"title": "新简讯", "summary": "摘要", "body": "正文", "slug": "fresh-note"},
    )
    news_id = created.json()["newsId"]
    blocked = client.post(f"/api/v1/staff/news/{news_id}/publish", headers=editor, json={"expectedVersion": 1})
    assert blocked.status_code == 422
    saved = client.post(
        f"/api/v1/staff/news/{news_id}",
        headers=editor,
        json={
            "title": "新简讯",
            "summary": "摘要",
            "body": "正文",
            "sourceName": "学院布告",
            "sourceUrl": "/sources/source-bulletin",
            "expectedVersion": 1,
        },
    )
    conflict = client.post(
        f"/api/v1/staff/news/{news_id}",
        headers=editor,
        json={
            "title": "旧标签页",
            "summary": "摘要",
            "body": "正文",
            "sourceName": "学院布告",
            "sourceUrl": "/sources/source-bulletin",
            "expectedVersion": 1,
        },
    )
    assert conflict.status_code == 409
    published = client.post(
        f"/api/v1/staff/news/{news_id}/publish",
        headers=editor,
        json={"expectedVersion": saved.json()["version"]},
    )
    assert published.json()["state"] == "published"
    assert client.get("/news/fresh-note").status_code == 200
    withdrawn = client.post(
        f"/api/v1/staff/news/{news_id}/withdraw",
        headers=editor,
        json={"expectedVersion": published.json()["version"]},
    )
    assert withdrawn.json()["state"] == "withdrawn"
    hidden = client.get("/news/fresh-note")
    assert hidden.status_code == 404
    assert "新简讯" not in hidden.text


def test_w29_special_case_does_not_solve_parent(client):
    editor = login(client, "r@campus.example")
    special = client.post(
        "/api/v1/staff/problems/Q-B/events",
        headers=editor,
        json={
            "eventType": "formal_verification",
            "occurredOn": "2026-11",
            "datePrecision": "month",
            "scope": "special_case",
            "statementRef": "Q-B 特例",
            "sourceTitle": "又一次特例核验",
            "sourceHref": "/sources/source-02",
            "affectsOverall": False,
            "intentId": "event-special-01",
        },
    )
    assert special.status_code == 200, special.text
    assert client.get("/api/v1/problems/Q-A").json()["overallStatus"] == "pending_verification"
    basis = client.post('/api/v1/staff/problems/Q-A/events', headers=editor, json={
        'eventType': 'formal_verification', 'occurredOn': '2026-11-24', 'datePrecision': 'day',
        'scope': 'overall', 'statementRef': 'Q-A 原题', 'sourceTitle': '总体证据',
        'sourceHref': '/sources/source-01', 'verificationStatus': 'accepted', 'intentId': 'event-overall-basis'})
    assert basis.status_code == 200
    overall = client.post(
        "/api/v1/staff/problems/Q-A/events",
        headers=editor,
        json={
            "eventType": "overall_verification",
            "occurredOn": "2026-11-24",
            "datePrecision": "day",
            "scope": "overall",
            "statementRef": "Q-A 原题",
            "sourceTitle": "总体核验记录",
            "sourceHref": "/sources/source-01",
            "affectsOverall": True,
            "verificationStatus": "accepted",
            "basisEventIds": [basis.json()['eventId']],
            "intentId": "event-overall-01",
        },
    )
    assert overall.status_code == 200, overall.text
    assert client.get("/api/v1/problems/Q-A").json()["overallStatus"] == "verified"
    retracted = client.post(
        "/api/v1/staff/problems/Q-A/events",
        headers=editor,
        json={
            "eventType": "retraction",
            "occurredOn": "2026-11-24",
            "datePrecision": "day",
            "scope": "overall",
            "statementRef": "Q-A 原题",
            "sourceTitle": "撤回总体依据",
            "sourceHref": "/sources/source-01",
            "affectsOverall": True,
            "supersedesId": overall.json()["eventId"],
            "intentId": "event-retract-01",
        },
    )
    assert retracted.status_code == 200, retracted.text
    assert client.get("/api/v1/problems/Q-A").json()["overallStatus"] == "pending_verification"
    crossed = client.post(
        "/api/v1/staff/problems/Q-A/events",
        headers=editor,
        json={
            "eventType": "retraction",
            "occurredOn": "2026-11-24",
            "datePrecision": "day",
            "scope": "overall",
            "statementRef": "Q-A 原题",
            "sourceTitle": "错误地跨题撤回",
            "affectsOverall": True,
            "supersedesId": "E2",
            "intentId": "event-cross-01",
        },
    )
    assert crossed.status_code == 422


def test_news_submission_status_is_private_minimal_and_idempotent(client):
    author = login(client, "lin.an@campus.example")
    other = login(client, "qiao.bei@outside.example")
    intent = "news-status-recovery-01"
    path = f"/api/v1/me/submissions/news/{intent}"
    assert client.get(path, headers=author).json() == {"found": False}
    payload = {"title": "合成私密投稿", "summary": "摘要", "body": "不应出现在状态查询",
               "sourceName": "合成来源", "sourceUrl": "https://example.test/recovery-71",
               "intentId": intent}
    submitted = client.post("/api/v1/news/submissions", headers=author, json=payload)
    assert submitted.status_code == 200
    status = client.get(path, headers=author)
    assert status.status_code == 200
    assert status.headers["cache-control"] == "private, no-store"
    assert status.json() == {"found": True, "kind": "news", "newsId": submitted.json()["newsId"], "duplicate": False}
    assert "不应出现在状态查询" not in status.text
    assert client.get(path, headers=other).json() == {"found": False}
    client.cookies.clear()
    assert client.get(path).status_code == 401
    assert client.post("/api/v1/news/submissions", headers=author, json=payload).json()["newsId"] == submitted.json()["newsId"]


def test_w28_three_news_sources_stay_drafts_until_edited(client):
    member = login(client, "lin.an@campus.example")
    submission = {
        "title": "会员投稿",
        "summary": "同一来源只保留一条。",
        "body": "正文",
        "sourceName": "会员",
        "sourceUrl": "https://example.test/lead-1",
        "intentId": "w28-member-submit-01",
    }
    first = client.post("/api/v1/news/submissions", headers=member, json=submission)
    assert first.status_code == 200, first.text
    assert first.json()["state"] == "draft"
    again = client.post(
        "/api/v1/news/submissions",
        headers=member,
        json={**submission, "intentId": "w28-member-submit-02", "title": "重复投稿"},
    )
    assert again.json()["newsId"] == first.json()["newsId"]
    assert again.json()["duplicate"] is True
    receipt = client.get("/api/v1/me/submissions/news/w28-member-submit-02", headers=member)
    assert receipt.json() == {"found": True, "kind": "news", "newsId": first.json()["newsId"], "duplicate": True}
    assert client.get(f"/news/{first.json()['slug']}").status_code == 404
    editor = login(client, "e@campus.example")
    manual = client.post(
        "/api/v1/staff/news",
        headers=editor,
        json={"title": "编辑手稿", "summary": "摘要", "body": "正文", "slug": "editor-note", "intentId": "w28-editor-01"},
    )
    assert manual.status_code == 200, manual.text
    feed = {
        "intentId": "w28-feed-01",
        "items": [
            {
                "title": "线索重复",
                "summary": "应并入会员稿",
                "body": "正文",
                "sourceName": "通讯",
                "sourceUrl": "https://example.test/lead-1",
            },
            {
                "title": "新线索",
                "summary": "另一条",
                "body": "正文",
                "sourceName": "通讯",
                "sourceUrl": "https://example.test/lead-2",
            },
        ],
    }
    ingested = client.post("/api/v1/staff/news/ingest", headers=editor, json=feed)
    assert ingested.status_code == 200, ingested.text
    assert ingested.json()["created"] == 1
    assert ingested.json()["reused"] == 1
    assert ingested.json()["published"] == 0
    replay = client.post("/api/v1/staff/news/ingest", headers=editor, json=feed)
    assert replay.json() == ingested.json()
    second = client.post(
        "/api/v1/staff/news/ingest",
        headers=editor,
        json={**feed, "intentId": "w28-feed-02"},
    )
    assert second.json()["created"] == 0
    assert second.json()["reused"] == 2
    before = client.get("/api/v1/staff/news", headers=editor).json()["items"]
    failed = client.post(
        "/api/v1/staff/news/ingest",
        headers=editor,
        json={"intentId": "w28-feed-timeout", "upstream": "timeout", "items": feed["items"]},
    )
    assert failed.status_code == 503
    assert client.get("/api/v1/staff/news", headers=editor).json()["items"] == before
    origins = {item["title"]: item["origin"] for item in before}
    assert origins["会员投稿"] == "member"
    assert "feed" in origins.values()
    linked = client.post(
        f"/api/v1/staff/news/{first.json()['newsId']}",
        headers=editor,
        json={
            "title": "会员投稿",
            "summary": "同一来源只保留一条。",
            "body": "正文",
            "sourceName": "学院数学通讯（合成）",
            "sourceUrl": "https://example.test/lead-1",
            "problemUid": "Q-A",
            "topicId": 102,
            "postNumber": 3,
            "expectedVersion": first.json()["version"],
        },
    )
    assert linked.status_code == 200, linked.text
    published = client.post(
        f"/api/v1/staff/news/{first.json()['newsId']}/publish",
        headers=editor,
        json={"expectedVersion": linked.json()["version"]},
    )
    assert published.json()["state"] == "published"
    detail = client.get(f"/api/v1/news/{first.json()['slug']}").json()
    assert detail["problemUids"] == ["Q-A"]
    assert detail["discussion"]["topicId"] == 102
    assert detail["discussion"]["postNumber"] == 3
    assert client.get("/api/v1/problems/Q-A").json()["overallStatus"] == "pending_verification"


def test_w19_concurrent_approval_publishes_once(client):
    author = login(client, "lin.an@campus.example")
    created = client.post(
        "/api/v1/discussions",
        headers=author,
        json={
            "communityId": "number-theory",
            "title": "并发审核的证明",
            "sourceMarkdown": "只应公开一次。",
            "intentId": "race-topic-01",
        },
    )
    topic_id = created.json()["topicId"]
    version = created.json()["version"]
    db_path = client.app.state.settings.db_path
    barrier = threading.Barrier(2)
    results = []

    def approve(user_id, intent):
        conn = connect(db_path)
        user = conn.execute("SELECT * FROM users WHERE forum_user_id = ?", (user_id,)).fetchone()
        try:
            barrier.wait(timeout=5)
            _run(
                conn,
                lambda: _review_topic(
                    conn,
                    user,
                    topic_id,
                    {
                        "action": "approve",
                        "reason": "并发通过",
                        "expectedVersion": version,
                        "intentId": intent,
                    },
                ),
            )
            results.append("ok")
        except ApiError as exc:
            results.append(exc.status)
        finally:
            conn.close()

    threads = [
        threading.Thread(target=approve, args=("user-s1", "race-approve-s1")),
        threading.Thread(target=approve, args=("user-s2", "race-approve-s2")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results, key=str) == [409, "ok"]
    with connect(db_path) as conn:
        state = conn.execute("SELECT state FROM topics WHERE id = ?", (topic_id,)).fetchone()["state"]
    assert state == "published"


def test_block_changes_personal_feed_without_hiding_public_discussion(client):
    reader = login(client, "qiao.bei@outside.example")
    before = client.get("/api/v1/me/feed", headers=reader)
    assert before.status_code == 200
    assert any(item["id"] == 102 for item in before.json()["items"])
    blocked = client.put("/api/v1/me/blocks/lin-an", headers=reader)
    assert blocked.status_code == 200
    assert blocked.json() == {"handle": "lin-an", "blocked": True}
    blocks = client.get("/api/v1/me/blocks", headers=reader)
    assert blocks.status_code == 200
    assert blocks.headers["cache-control"] == "private, no-store"
    assert any(item["handle"] == "lin-an" for item in blocks.json()["items"])
    hidden = client.get("/api/v1/me/feed", headers=reader).json()["items"]
    assert all(item["id"] != 102 for item in hidden)
    assert client.get("/api/v1/discussions/102").status_code == 200
    assert client.put("/api/v1/me/blocks/qiao-bei", headers=reader).status_code == 422
    opened = client.delete("/api/v1/me/blocks/lin-an", headers=reader)
    assert opened.json()["blocked"] is False
    restored = client.get("/api/v1/me/feed", headers=reader).json()["items"]
    assert any(item["id"] == 102 for item in restored)
    created = client.post(
        "/api/v1/auth/register",
        json={
            "email": "fresh.reader@outside.example",
            "handle": "fresh-reader",
            "nickname": "新读者",
            "password": "mailbox-pass",
        },
    )
    assert created.status_code == 200
    fresh = login(client, "fresh.reader@outside.example", "mailbox-pass")
    seen = client.get("/api/v1/me/feed", headers=fresh).json()["items"]
    assert any(item["id"] == 102 for item in seen)


def test_logout_keeps_account_and_closure_revokes_every_session_once(client):
    email = "close.me@outside.example"
    password = "mailbox-pass"
    created = client.post(
        "/api/v1/auth/register",
        json={"email": email, "handle": "close-me", "nickname": "待注销", "password": password},
    )
    assert created.status_code == 200
    first = login(client, email, password)
    second = login(client, email, password)
    logged_out = client.post("/api/v1/auth/logout", headers=first)
    assert logged_out.json()["accountClosed"] is False
    assert client.get("/api/v1/me", headers=first).status_code == 401
    assert client.get("/api/v1/me", headers=second).status_code == 200
    other = login(client, "lin.an@campus.example")
    refused = client.post(
        "/api/v1/account/closure",
        headers=second,
        json={"email": email, "password": password, "confirmation": "退出", "intentId": "close-intent-bad"},
    )
    assert refused.status_code == 422
    assert "不是只退出这一台设备" in refused.json()["error"]["message"]
    assert client.get("/api/v1/me", headers=second).status_code == 200
    mismatch = client.post(
        "/api/v1/account/closure",
        headers=other,
        json={
            "email": email,
            "password": password,
            "confirmation": "注销社区账号",
            "intentId": "close-intent-other",
        },
    )
    assert mismatch.status_code == 403
    closed = client.post(
        "/api/v1/account/closure",
        headers=second,
        json={
            "email": email,
            "password": password,
            "confirmation": "注销社区账号",
            "intentId": "close-intent-01",
        },
    )
    assert closed.status_code == 200, closed.text
    receipt = closed.json()
    assert receipt["duplicate"] is False
    assert receipt["wechatUnbindOnly"] is False
    assert receipt["scope"] == "community-account"
    assert receipt["supportEmail"] == "support@campus.example"
    assert "email" not in receipt
    assert client.get("/api/v1/me", headers=first).status_code == 401
    assert client.get("/api/v1/me", headers=second).status_code == 401
    assert client.get("/api/v1/me", headers=other).status_code == 200
    again = client.post(
        "/api/v1/account/closure",
        json={
            "email": email,
            "password": password,
            "confirmation": "注销社区账号",
            "intentId": "close-intent-02",
        },
    )
    assert again.status_code == 200
    assert again.json()["closureId"] == receipt["closureId"]
    assert again.json()["duplicate"] is True
    denied = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert denied.status_code == 403
    assert client.get("/api/v1/discussions/102").status_code == 200
    looked_up = client.get(f"/api/v1/account/closures/{receipt['closureId']}")
    assert looked_up.json()["closureId"] == receipt["closureId"]
    assert "duplicate" not in looked_up.json()
    assert "email" not in looked_up.json()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "site.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "test-secret")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as test_client:
        yield test_client
