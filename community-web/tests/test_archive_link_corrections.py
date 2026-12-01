import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from site_app.archive.importer import apply_document, rollback
from site_app.db import connect
from test_archive_discussion_links import client, login
from test_w08_archive import _batch


def action(client, headers, topic, operation, version, intent, **extra):
    return client.post(f'/api/v1/staff/problems/Q-A/discussion-links/{topic}/actions', headers=headers,
                       json={'action': operation, 'expectedVersion': version, 'intentId': intent,
                             'reason': '合成数据核对记录', **extra})


def public_links(client):
    return client.get('/api/v1/problems/Q-A').json()['discussions']


def test_withdraw_restore_and_retry_keep_history_and_evidence(client):
    editor = login(client, 'r@campus.example')
    before = client.get('/api/v1/problems/Q-A').json()
    withdrawn = action(client, editor, 102, 'withdraw', 1, 'link-withdraw-01')
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()['state'] == 'withdrawn' and withdrawn.json()['version'] == 2
    assert all(link['topicId'] != 102 for link in public_links(client))
    assert 'Q-A' not in client.get('/api/v1/discussions/102').json()['problemUids']
    hidden = client.post('/api/v1/staff/problems/Q-A/discussion-links', headers=editor,
                         json={'topicId': 102, 'postNumber': 3})
    assert hidden.status_code == 409
    restored = action(client, editor, 102, 'restore', 2, 'link-restore-01')
    assert restored.status_code == 200 and restored.json()['state'] == 'visible'
    assert restored.json()['version'] == 3
    assert any(link['topicId'] == 102 and link['postNumber'] == 3 for link in public_links(client))
    retry = action(client, editor, 102, 'withdraw', 1, 'link-withdraw-01')
    assert retry.status_code == 200 and retry.json()['replayed'] is True
    assert any(link['topicId'] == 102 for link in public_links(client))
    after = client.get('/api/v1/problems/Q-A').json()
    assert after['events'] == before['events'] and after['overallStatus'] == before['overallStatus']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute("SELECT action, old_post_number, new_post_number, reason FROM archive_topic_link_changes ORDER BY id").fetchall()
    assert [row[:3] for row in rows] == [('withdraw', 3, 3), ('restore', 3, 3)]
    assert all(row[3] == '合成数据核对记录' for row in rows)


def test_hidden_link_can_be_corrected_explicitly_without_losing_original(client):
    editor = login(client, 'r@campus.example')
    assert action(client, editor, 102, 'withdraw', 1, 'link-correct-withdraw').status_code == 200
    corrected = action(client, editor, 102, 'correct', 2, 'link-correct-new-floor', postNumber=1)
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()['postNumber'] == 1 and corrected.json()['version'] == 3
    assert any(link['topicId'] == 102 and link['postNumber'] == 1 for link in public_links(client))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute("SELECT action, old_post_number, new_post_number FROM archive_topic_link_changes ORDER BY id").fetchall()
    assert rows == [('withdraw', 3, 3), ('correct', 3, 1)]


def test_stale_version_wrong_target_or_missing_reason_never_changes_state(client):
    editor = login(client, 'r@campus.example')
    assert action(client, editor, 102, 'withdraw', 1, 'link-version-first').status_code == 200
    stale = action(client, editor, 102, 'restore', 1, 'link-version-stale')
    assert stale.status_code == 409
    reused = action(client, editor, 101, 'withdraw', 1, 'link-version-first')
    assert reused.status_code == 409
    no_reason = action(client, editor, 102, 'restore', 2, 'link-missing-reason', reason='')
    assert no_reason.status_code == 422
    assert all(link['topicId'] != 102 for link in public_links(client))


def test_restoration_requires_a_currently_public_floor(client):
    editor = login(client, 'r@campus.example')
    assert action(client, editor, 102, 'withdraw', 1, 'link-hide-source').status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
        db.commit()
    denied = action(client, editor, 102, 'restore', 2, 'link-no-public-floor')
    assert denied.status_code == 404
    assert all(link['topicId'] != 102 for link in public_links(client))


def test_action_requires_editor_and_form_csrf(client):
    url = '/api/v1/staff/problems/Q-A/discussion-links/102/actions'
    body = {'action': 'withdraw', 'expectedVersion': 1, 'intentId': 'link-auth-test', 'reason': '核对'}
    assert client.post(url, json=body).status_code in (401, 403)
    ordinary = login(client, 'lin.an@campus.example')
    assert client.post(url, headers=ordinary, json=body).status_code == 403
    assert client.post('/login', data={'email': 'r@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    assert client.post(url, json=body).status_code == 403
    form_url = '/staff/problems/Q-A/discussion-links/102/actions'
    assert client.post(form_url, data=body).status_code == 403
    page = client.get('/staff/problems/Q-A')
    csrf = re.search(r'name="linkCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post(form_url, data={**body, 'linkCsrf': csrf})
    assert response.status_code == 200 and '已撤回' in response.text
    page = client.get('/staff/problems/Q-A')
    assert '合成数据核对记录' not in client.get('/api/v1/problems/Q-A').text
    assert '恢复关联' in page.text and '核对' in page.text


def test_withdrawal_and_audit_survive_batch_switch_and_rollback(client):
    editor = login(client, 'r@campus.example')
    assert action(client, editor, 102, 'withdraw', 1, 'link-batch-withdraw').status_code == 200
    with connect(client.app.state.settings.db_path) as db:
        apply_document(db, _batch('link-correction-a', '合成批次甲'))
        apply_document(db, _batch('link-correction-b', '合成批次乙'))
        rollback(db, 'link-correction-a')
        assert db.execute("SELECT COUNT(*) FROM archive_topic_link_changes WHERE action='withdraw'").fetchone()[0] == 1
    assert all(link['topicId'] != 102 for link in public_links(client))


def test_audit_failure_rolls_back_visibility_change(client):
    editor = login(client, 'r@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("CREATE TRIGGER reject_link_change BEFORE INSERT ON archive_topic_link_changes "
                   "BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END")
        db.commit()
    with pytest.raises(sqlite3.IntegrityError):
        action(client, editor, 102, 'withdraw', 1, 'link-change-rollback')
    assert any(link['topicId'] == 102 for link in public_links(client))


def test_concurrent_editors_cannot_both_use_the_same_version(client):
    editor = login(client, 'r@campus.example')
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda intent: action(client, editor, 102, 'withdraw', 1, intent).status_code,
                                ['link-concurrent-one', 'link-concurrent-two']))
    assert sorted(results) == [200, 409]
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM archive_topic_link_changes WHERE action='withdraw'").fetchone()[0] == 1


@pytest.mark.parametrize('overrides', [
    {'action': []}, {'action': {}}, {'expectedVersion': True}, {'expectedVersion': 'a'},
    {'reason': ['not text']}, {'reason': 'x' * 501},
])
def test_malformed_action_fields_are_rejected(client, overrides):
    editor = login(client, 'r@campus.example')
    payload = {'action': 'withdraw', 'expectedVersion': 1, 'reason': '合成核对', 'intentId': 'link-bad-fields'}
    response = client.post('/api/v1/staff/problems/Q-A/discussion-links/102/actions', headers=editor,
                           json={**payload, **overrides})
    assert response.status_code == 422
    assert any(link['topicId'] == 102 for link in public_links(client))


def test_unrepresentable_topic_id_is_rejected_without_database_error(client):
    editor = login(client, 'r@campus.example')
    response = action(client, editor, 10**30, 'withdraw', 1, 'link-too-large-topic')
    assert response.status_code == 422
    assert any(link['topicId'] == 102 for link in public_links(client))
