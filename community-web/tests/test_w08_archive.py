import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.archive.importer import ImportError, apply_document, dry_run, rollback
from site_app.db import connect
from site_app.main import create_app

SECRET = "撤下标题-仅批次内"


def _batch(batch_id: str, title: str) -> dict:
    return {
        "batchId": batch_id,
        "problems": [
            {
                "problemUid": "Q-A",
                "title": title,
                "statement": "永久编号仍是 Q-A。",
                "assumptions": "紧性假设",
                "overallStatus": "pending_verification",
                "scopeKind": "overall",
                "classifications": ["11N99"],
                "aliases": ["Q-OLD"],
                "sources": [
                    {
                        "id": "source-01",
                        "title": "合成讲义：紧性假设笔记",
                        "locator": "第 2 节",
                        "href": "/sources/source-01",
                    }
                ],
                "events": [
                    {
                        "id": "E1",
                        "eventType": "author_claim",
                        "occurredOn": "2024",
                        "datePrecision": "year",
                        "scope": "overall",
                        "statementRef": "Q-A",
                        "sourceTitle": "作者在第 3 楼的公开讲解",
                        "sourceHref": "/discussions/102#post-3",
                        "verificationStatus": "submitted",
                        "affectsOverall": False,
                    }
                ],
            },
            {
                "problemUid": "Q-B",
                "title": "Q-A 的有限域特例",
                "statement": "核验这个特例不会把原题标成已解决。",
                "assumptions": "有限域",
                "overallStatus": "pending_verification",
                "scopeKind": "special_case",
                "parentUid": "Q-A",
                "classifications": ["11T99"],
                "sources": [
                    {"id": "source-02", "title": "特例说明", "locator": "第 1 节", "href": "/sources/source-02"}
                ],
            },
        ],
        "withdrawn": [{"problemUid": "Q-HIDDEN", "title": SECRET, "withdrawn": True}],
        "cards": [
            {"cardUid": "card-1", "problemUid": "Q-A"},
            {"cardUid": "card-2", "problemUid": "Q-A"},
            {"cardUid": "card-orphan", "problemUid": None, "isolationReason": "没有核准的永久编号"},
        ],
    }


def test_imported_floor_without_recorded_version_stays_unverified(client):
    doc = _batch('unverified-floor-import', '旧证据')
    base = doc['problems'][0]['events'][0]
    doc['problems'][0]['events'] += [
        {**base, 'id': 'E10', 'eventType': 'independent_review', 'verificationStatus': 'accepted'},
        {**base, 'id': 'E11', 'eventType': 'overall_verification', 'verificationStatus': 'accepted',
         'affectsOverall': True, 'basisEventIds': ['E10']},
    ]
    with connect(Path(os.environ['COMMUNITY_DB'])) as conn:
        apply_document(conn, doc)
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    assert next(e for e in detail['events'] if e['id'] == 'E10')['sourceVersionState'] == 'unverified'
    assert next(e for e in detail['events'] if e['id'] == 'E11')['basisState'] == 'unavailable'


def test_site_floor_binding_survives_archive_reprojection(client):
    db = Path(os.environ['COMMUNITY_DB'])
    with connect(db) as conn:
        apply_document(conn, _batch('floor-binding-a', '来源版本甲'))
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    headers = {'Authorization': 'Bearer ' + login.json()['token']}
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '站内原楼', 'sourceHref': '/discussions/102#post-3', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=headers,
                           json={**base, 'eventType': 'independent_review', 'intentId': 'projection-floor-evidence'})
    assert evidence.status_code == 200
    event_id = evidence.json()['eventId']
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=headers,
                           json={**base, 'eventType': 'overall_verification', 'affectsOverall': True,
                                 'basisEventIds': [event_id], 'intentId': 'projection-floor-decision'})
    assert decision.status_code == 200 and decision.json()['overallStatus'] == 'verified'
    with connect(db) as conn:
        apply_document(conn, _batch('floor-binding-b', '来源版本乙'))
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'verified'
    assert next(e for e in detail['events'] if e['id'] == event_id)['sourceVersionState'] == 'valid'
    with connect(db) as conn:
        conn.execute('UPDATE posts SET version = version + 1 WHERE topic_id = 102 AND post_number = 3')
        conn.commit()
        rollback(conn, 'floor-binding-a')
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    assert next(e for e in detail['events'] if e['id'] == event_id)['sourceVersionState'] == 'changed'


def test_archive_switch_retains_editor_events_and_retraction_overlay(client):
    db = Path(os.environ['COMMUNITY_DB'])
    first = _batch('overlay-a', '保留站内编辑记录')
    with connect(db) as conn:
        apply_document(conn, first)
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    headers = {'Authorization': 'Bearer ' + login.json()['token']}
    basis = client.post('/api/v1/staff/problems/Q-A/events', headers=headers, json={
        'eventType': 'formal_verification', 'verificationStatus': 'accepted', 'occurredOn': '2026-11-24',
        'datePrecision': 'day', 'scope': 'overall', 'statementRef': 'Q-A 原题', 'sourceTitle': '站内依据',
        'sourceHref': '/sources/source-01', 'intentId': 'overlay-basis-01'})
    assert basis.status_code == 200
    payload = {'eventType': 'overall_verification', 'occurredOn': '2026-11-24', 'datePrecision': 'day',
               'scope': 'overall', 'statementRef': 'Q-A 原题', 'sourceTitle': '站内总体核验',
               'sourceHref': '/sources/source-01', 'affectsOverall': True, 'verificationStatus': 'accepted',
               'basisEventIds': [basis.json()['eventId']], 'intentId': 'overlay-event-01'}
    created = client.post('/api/v1/staff/problems/Q-A/events', headers=headers, json=payload)
    assert created.status_code == 200, created.text
    event_id = created.json()['eventId']
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    second = _batch('overlay-b', '更新批次')
    with connect(db) as conn:
        apply_document(conn, second)
    after = client.get('/api/v1/problems/Q-A').json()
    assert after['title'] == '更新批次'
    assert after['overallStatus'] == 'verified'
    assert any(event['id'] == event_id and event['sourceTitle'] == '站内总体核验' for event in after['events'])
    replay = client.post('/api/v1/staff/problems/Q-A/events', headers=headers, json=payload)
    assert replay.status_code == 200 and replay.json()['eventId'] == event_id
    with connect(db) as conn:
        rollback(conn, 'overlay-a')
    restored = client.get('/api/v1/problems/Q-A').json()
    assert restored['overallStatus'] == 'verified'
    assert any(event['id'] == event_id for event in restored['events'])
    with connect(db) as conn:
        rollback(conn, 'overlay-b')

    collision = _batch('overlay-conflict', '冲突不可覆盖')
    collision['problems'][0]['events'][0]['id'] = event_id
    with connect(db) as conn:
        with pytest.raises(ImportError, match='事件编号'):
            apply_document(conn, collision)
    assert client.get('/api/v1/problems/Q-A').json()['title'] == '更新批次'
    assert any(event['id'] == event_id for event in client.get('/api/v1/problems/Q-A').json()['events'])

    reused_source = _batch('overlay-source-conflict', '不可改指向')
    reused_source['problems'][0]['sources'][0]['href'] = 'https://example.test/different-source'
    reused_source['withdrawn'].append({'problemUid': 'Q-ROLLBACK', 'title': '失败事务不能撤下', 'withdrawn': True})
    with connect(db) as conn:
        with pytest.raises(ImportError, match='来源编号'):
            apply_document(conn, reused_source)
        assert conn.execute("SELECT 1 FROM archive_withdrawn WHERE problem_uid = 'Q-ROLLBACK'").fetchone() is None
    assert client.get('/api/v1/sources/source-01').json()['href'] == '/sources/source-01'
    missing_source = _batch('overlay-source-missing', '不可丢失来源')
    missing_source['problems'][0]['sources'] = [{'id': 'other-source', 'title': '替代来源', 'locator': '一', 'href': 'https://example.test/other'}]
    with connect(db) as conn:
        with pytest.raises(ImportError, match='引用的来源'):
            apply_document(conn, missing_source)
    assert client.get('/api/v1/problems/Q-A').json()['title'] == '更新批次'

    withdrawn = _batch('overlay-c', '不会公开')
    withdrawn['problems'] = []
    withdrawn['cards'] = []
    withdrawn['withdrawn'] += [{'problemUid': 'Q-A', 'title': '撤下原题', 'withdrawn': True},
                               {'problemUid': 'Q-B', 'title': '撤下特例', 'withdrawn': True}]
    with connect(db) as conn:
        apply_document(conn, withdrawn)
        rollback(conn, 'overlay-a')
    assert client.get('/api/v1/problems/Q-A').status_code == 404
    assert client.get('/api/v1/problems/Q-B').status_code == 404
    assert client.get('/api/v1/sources/source-01').status_code == 404
    assert '站内总体核验' not in client.get('/api/v1/problems').text
    assert client.get('/api/v1/search', params={'q': 'Q-A', 'scope': 'problem'}).json()['items'] == []
    with connect(db) as conn:
        assert conn.execute('SELECT source_title FROM archive_editor_events WHERE id = ?', (event_id,)).fetchone()[0] == '站内总体核验'


def test_archive_migrates_legacy_editor_event_from_durable_receipt(client):
    from site_app.db import init_db
    db = Path(os.environ['COMMUNITY_DB'])
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    headers = {'Authorization': 'Bearer ' + login.json()['token']}
    result = client.post('/api/v1/staff/problems/Q-A/events', headers=headers, json={
        'eventType': 'author_claim', 'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall',
        'statementRef': 'Q-A', 'sourceTitle': '迁移前站内证据', 'intentId': 'legacy-editor-event'})
    assert result.status_code == 200
    event_id = result.json()['eventId']
    with connect(db) as conn:
        conn.execute('DROP TABLE IF EXISTS archive_editor_events')
        conn.commit()
    init_db(db)
    init_db(db)
    with connect(db) as conn:
        apply_document(conn, _batch('legacy-recovery', '迁移后'))
    detail = client.get('/api/v1/problems/Q-A').json()
    assert any(event['id'] == event_id and event['sourceTitle'] == '迁移前站内证据' for event in detail['events'])


def test_archive_switch_rejects_lost_editor_reference(client):
    db = Path(os.environ['COMMUNITY_DB'])
    with connect(db) as conn:
        apply_document(conn, _batch('reference-a', '原始批次'))
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    result = client.post('/api/v1/staff/problems/Q-A/events', headers={'Authorization': 'Bearer ' + login.json()['token']}, json={
        'eventType': 'retraction', 'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall',
        'statementRef': 'Q-A', 'sourceTitle': '撤回原记录', 'supersedesId': 'E1', 'intentId': 'reference-retraction'})
    assert result.status_code == 200, result.text
    candidate = _batch('reference-b', '不能丢失依据')
    candidate['problems'][0]['events'] = []
    with connect(db) as conn:
        with pytest.raises(ImportError, match='引用的事件'):
            apply_document(conn, candidate)
    assert client.get('/api/v1/problems/Q-A').json()['title'] == '原始批次'
    changed = _batch('reference-changed', '不能改写原事件')
    changed['problems'][0]['events'][0]['statementRef'] = '另一命题'
    with connect(db) as conn:
        with pytest.raises(ImportError, match='引用的事件'):
            apply_document(conn, changed)
    assert client.get('/api/v1/problems/Q-A').json()['title'] == '原始批次'


def test_archived_event_identifiers_are_not_reused(client):
    db = Path(os.environ['COMMUNITY_DB'])
    first = _batch('reserved-a', '第一批')
    first['problems'][0]['events'][0]['id'] = 'E2'
    with connect(db) as conn:
        apply_document(conn, first)
        apply_document(conn, _batch('reserved-b', '第二批'))
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    result = client.post('/api/v1/staff/problems/Q-A/events', headers={'Authorization': 'Bearer ' + login.json()['token']}, json={
        'eventType': 'author_claim', 'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall',
        'statementRef': 'Q-A', 'sourceTitle': '新编辑证据', 'intentId': 'reserved-editor-event'})
    assert result.status_code == 200 and result.json()['eventId'] != 'E2'
    with connect(db) as conn:
        rollback(conn, 'reserved-a')
    assert any(event['id'] == result.json()['eventId'] for event in client.get('/api/v1/problems/Q-A').json()['events'])


def test_archive_rejects_duplicate_missing_and_cyclic_event_links():
    for target in ('missing', 'self', 'duplicate', 'cycle'):
        batch = _batch('invalid-' + target, '无效事件')
        event = batch['problems'][0]['events'][0]
        if target == 'missing':
            event['supersedesId'] = 'E-NOT-FOUND'
        elif target == 'self':
            event['supersedesId'] = event['id']
        elif target == 'duplicate':
            batch['problems'][1]['events'] = [dict(event)]
        else:
            other = {**event, 'id': 'E-SECOND', 'supersedesId': event['id']}
            event['supersedesId'] = other['id']
            batch['problems'][0]['events'].append(other)
        with pytest.raises(ImportError):
            dry_run(batch)


def test_nonpublic_editor_event_does_not_reappear_after_batch_switch(client):
    db = Path(os.environ['COMMUNITY_DB'])
    with connect(db) as conn:
        apply_document(conn, _batch('private-a', '第一批'))
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    response = client.post('/api/v1/staff/problems/Q-A/events', headers={'Authorization': 'Bearer ' + login.json()['token']}, json={
        'eventType': 'author_claim', 'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall',
        'statementRef': 'Q-A', 'sourceTitle': '不应重新公开的证据', 'intentId': 'private-editor-event'})
    assert response.status_code == 200
    event_id = response.json()['eventId']
    with connect(db) as conn:
        conn.execute('UPDATE events SET is_public = 0 WHERE id = ?', (event_id,))
        conn.commit()
        apply_document(conn, _batch('private-b', '第二批'))
    assert '不应重新公开的证据' not in client.get('/api/v1/problems/Q-A').text


def test_nonpublic_imported_event_stays_hidden_on_switch_and_rollback(client):
    db = Path(os.environ['COMMUNITY_DB'])
    first = _batch('hidden-event-a', '第一批')
    first['problems'][0]['events'].append({**first['problems'][0]['events'][0], 'id': 'E7', 'supersedesId': 'E1'})
    second = _batch('hidden-event-b', '第二批')
    second['problems'][0]['events'].append({**second['problems'][0]['events'][0], 'id': 'E7', 'supersedesId': 'E1'})
    with connect(db) as conn:
        apply_document(conn, first)
        conn.execute("UPDATE events SET is_public = 0 WHERE id = 'E1'")
        conn.commit()
        apply_document(conn, second)
    assert not any(event['id'] in {'E1', 'E7'} for event in client.get('/api/v1/problems/Q-A').json()['events'])
    with connect(db) as conn:
        rollback(conn, 'hidden-event-a')
    assert not any(event['id'] in {'E1', 'E7'} for event in client.get('/api/v1/problems/Q-A').json()['events'])


def test_imported_basis_and_site_decision_survive_batch_projection(client):
    db = Path(os.environ['COMMUNITY_DB'])
    def batch(batch_id):
        doc = _batch(batch_id, '带依据的批次')
        basis = {**doc['problems'][0]['events'][0], 'id': 'E10', 'eventType': 'formal_verification',
                     'scope': 'overall', 'verificationStatus': 'accepted', 'sourceTitle': '可追溯依据',
                     'sourceHref': '/sources/source-01'}
        doc['problems'][0]['events'].append(basis)
        return doc
    first = batch('basis-archive-a')
    with connect(db) as conn:
        apply_document(conn, first)
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    result = client.post('/api/v1/staff/problems/Q-A/events', headers={'Authorization': 'Bearer ' + login.json()['token']}, json={
        'eventType': 'overall_verification', 'verificationStatus': 'accepted', 'occurredOn': '2026',
        'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A', 'sourceTitle': '站内总体决定',
        'basisEventIds': ['E10'], 'affectsOverall': True, 'intentId': 'archive-basis-decision'})
    assert result.status_code == 200, result.text
    with connect(db) as conn:
        apply_document(conn, batch('basis-archive-b'))
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    missing = batch('basis-archive-missing')
    missing['problems'][0]['events'] = [event for event in missing['problems'][0]['events'] if event['id'] != 'E10']
    with connect(db) as conn:
        with pytest.raises(ImportError, match='引用的事件'):
            apply_document(conn, missing)
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    with connect(db) as conn:
        conn.execute("UPDATE events SET is_public = 0 WHERE id = 'E10'")
        conn.commit()
        apply_document(conn, batch('basis-archive-hidden'))
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    decision = next(event for event in detail['events'] if event['id'] == result.json()['eventId'])
    assert decision['basisState'] == 'unavailable' and decision['basisEventIds'] == []


def test_imported_overall_basis_is_retained_and_site_retraction_survives_rollback(client):
    db = Path(os.environ['COMMUNITY_DB'])
    def batch(batch_id):
        doc = _batch(batch_id, '批次总体核验')
        basis = {**doc['problems'][0]['events'][0], 'id': 'E10', 'eventType': 'independent_review',
                     'scope': 'overall', 'verificationStatus': 'accepted', 'sourceTitle': '独立评审',
                     'sourceHref': '/sources/source-01'}
        decision = {**basis, 'id': 'E11', 'eventType': 'overall_verification', 'affectsOverall': True,
                    'basisEventIds': ['E10'], 'sourceTitle': '总体决定'}
        doc['problems'][0]['events'] += [basis, decision]
        return doc
    with connect(db) as conn:
        apply_document(conn, batch('basis-import-a'))
        apply_document(conn, batch('basis-import-b'))
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'verified'
    assert next(event for event in detail['events'] if event['id'] == 'E11')['basisEventIds'] == ['E10']
    login = client.post('/api/v1/auth/login', json={'email': 'r@campus.example', 'password': 'fixture-password'})
    result = client.post('/api/v1/staff/problems/Q-A/events', headers={'Authorization': 'Bearer ' + login.json()['token']}, json={
        'eventType': 'retraction', 'verificationStatus': 'accepted', 'occurredOn': '2026', 'datePrecision': 'year',
        'scope': 'overall', 'statementRef': 'Q-A', 'sourceTitle': '撤回评审', 'supersedesId': 'E10',
        'intentId': 'archive-retract-basis'})
    assert result.status_code == 200
    with connect(db) as conn:
        rollback(conn, 'basis-import-a')
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    assert next(event for event in detail['events'] if event['id'] == 'E11')['basisState'] == 'unavailable'
    assert any(event['id'] == result.json()['eventId'] for event in detail['events'])


def test_imported_retraction_cannot_be_erased_by_rolling_back_batch(client):
    db = Path(os.environ['COMMUNITY_DB'])
    first = _batch('imported-withdrawal-a', '总体依据')
    base = first['problems'][0]['events'][0]
    basis = {**base, 'id': 'E10', 'eventType': 'formal_verification', 'verificationStatus': 'accepted',
             'sourceHref': '/sources/source-01'}
    decision = {**basis, 'id': 'E11', 'eventType': 'overall_verification', 'affectsOverall': True,
                'basisEventIds': ['E10']}
    first['problems'][0]['events'] += [basis, decision]
    second = json.loads(json.dumps(first))
    second['batchId'] = 'imported-withdrawal-b'
    second['problems'][0]['events'].append({**base, 'id': 'E12', 'eventType': 'retraction',
                                            'verificationStatus': 'accepted', 'supersedesId': 'E10'})
    with connect(db) as conn:
        apply_document(conn, first)
        apply_document(conn, second)
        notices = conn.execute("SELECT body FROM notifications WHERE body LIKE '%总体核验依据%' AND user_id = (SELECT forum_user_id FROM users WHERE handle = 'ruan-dang')").fetchall()
        assert len(notices) == 1
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'
    changed = json.loads(json.dumps(second))
    changed['batchId'] = 'imported-withdrawal-conflict'
    changed['problems'][0]['events'][-1]['sourceTitle'] = '不应覆盖原撤回来源'
    with connect(db) as conn:
        with pytest.raises(ImportError, match='撤回事件不能改写'):
            apply_document(conn, changed)
    with connect(db) as conn:
        rollback(conn, 'imported-withdrawal-a')
        assert conn.execute("SELECT COUNT(*) FROM notifications WHERE body LIKE '%总体核验依据%' AND user_id = (SELECT forum_user_id FROM users WHERE handle = 'ruan-dang')").fetchone()[0] == 1
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    assert any(event['id'] == 'E12' for event in detail['events'])


def test_w08_replay_failure_and_rollback(client, tmp_path):
    db = Path(os.environ["COMMUNITY_DB"])
    original = client.get("/api/v1/problems/Q-A").json()["title"]
    batch_a = _batch("batch-a", "批次甲的标题")
    preview = dry_run(batch_a)
    assert preview["counts"] == {"problems": 2, "withdrawn": 1, "aliases": 1, "sources": 2, "events": 1, "cards": 3}
    assert client.get("/api/v1/problems/Q-A").json()["title"] == original

    missing_source = _batch("batch-bad", "不会公开")
    missing_source["problems"][0]["sources"] = []
    with connect(db) as conn:
        with pytest.raises(ImportError):
            apply_document(conn, missing_source)
    assert client.get("/api/v1/problems/Q-A").json()["title"] == original

    with connect(db) as conn:
        first = apply_document(conn, batch_a)
    assert first["replayed"] is False
    published = client.get("/api/v1/problems/Q-A")
    assert published.status_code == 200
    assert published.json()["title"] == "批次甲的标题"
    assert published.json()["overallStatus"] == "pending_verification"
    year = next(event for event in published.json()["events"] if event["id"] == "E1")
    assert year["occurredOn"] == "2024"
    assert year["datePrecision"] == "year"
    assert client.get("/api/v1/problems/Q-OLD").json()["problemUid"] == "Q-A"
    hidden = client.get("/api/v1/problems/Q-HIDDEN")
    assert hidden.status_code == 404
    assert SECRET not in hidden.text
    assert SECRET not in client.get("/api/v1/problems").text
    with connect(db) as conn:
        cards = conn.execute("SELECT card_uid, problem_uid, isolation_reason FROM cards ORDER BY card_uid").fetchall()
        problem_count = conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
        snapshot_count = conn.execute("SELECT COUNT(*) FROM archive_snapshot").fetchone()[0]
    assert problem_count == 2
    assert [(row["card_uid"], row["problem_uid"], row["isolation_reason"]) for row in cards] == [
        ("card-1", "Q-A", None),
        ("card-2", "Q-A", None),
        ("card-orphan", None, "没有核准的永久编号"),
    ]

    with connect(db) as conn:
        again = apply_document(conn, batch_a)
        after = conn.execute("SELECT COUNT(*) FROM problems").fetchone()[0]
        snapshots = conn.execute("SELECT COUNT(*) FROM archive_snapshot").fetchone()[0]
    assert again["replayed"] is True
    assert again["batchId"] == "batch-a"
    assert after == problem_count
    assert snapshots == snapshot_count

    batch_b = _batch("batch-b", "批次乙的标题")
    with connect(db) as conn:
        with pytest.raises(ImportError, match="候选写入中断"):
            apply_document(conn, batch_b, fail_after_rows=1)
        leftover = conn.execute("SELECT COUNT(*) FROM archive_snapshot WHERE batch_id = 'batch-b'").fetchone()[0]
    assert leftover == 0
    assert client.get("/api/v1/problems/Q-A").json()["title"] == "批次甲的标题"

    with connect(db) as conn:
        apply_document(conn, batch_b)
    assert client.get("/api/v1/problems/Q-A").json()["title"] == "批次乙的标题"
    with connect(db) as conn:
        rollback(conn, "batch-a")
    assert client.get("/api/v1/problems/Q-A").json()["title"] == "批次甲的标题"
    assert SECRET not in client.get("/api/v1/problems/Q-A").text

    command = [sys.executable, "-m", "site_app.archive.importer", "dry-run", str(tmp_path / "batch-a.json")]
    (tmp_path / "batch-a.json").write_text(json.dumps(batch_a, ensure_ascii=False), encoding="utf-8")
    env = os.environ.copy()
    env["SITE_ENV"] = "test"
    env["COMMUNITY_DB"] = str(db)
    env["DEMO_FIXTURES"] = "1"
    env["SESSION_SECRET"] = "test-secret"
    completed = subprocess.run(command, cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["counts"]["withdrawn"] == 1
    assert client.get("/api/v1/problems/Q-A").json()["title"] == "批次甲的标题"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "site.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "test-secret")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as test_client:
        yield test_client
