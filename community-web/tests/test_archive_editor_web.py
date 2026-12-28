import re
import sqlite3

from test_archive_discussion_links import client  # noqa: F401


EDITOR = 'r@campus.example'
MEMBER = 'lin.an@campus.example'
PASSWORD = 'fixture-password'


def form_login(client, email=EDITOR):
    client.post('/logout', follow_redirects=False)
    response = client.post('/login', data={'email': email, 'password': PASSWORD}, follow_redirects=False)
    assert response.status_code == 303


def one(db, sql, params=()):
    return db.execute(sql, params).fetchone()


def test_archive_listing_permissions_and_real_projection(client):
    assert client.get('/staff/problems', follow_redirects=False).status_code == 303
    form_login(client, MEMBER)
    denied = client.get('/staff/problems', follow_redirects=False)
    assert denied.status_code == 303 and denied.headers['location'].startswith('/login')
    assert 'Q-A' not in denied.text

    form_login(client)
    page = client.get('/staff/problems')
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'private, no-store'
    assert '站务' in page.text and '档案编辑' in page.text
    assert '关联楼层' in page.text and '最近记录' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        expected_title = one(db, "SELECT title FROM problems WHERE problem_uid='Q-A'")[0]
        expected_count = one(db, "SELECT COUNT(*) FROM topic_problems WHERE problem_uid='Q-A'")[0]
        latest_event = one(db, "SELECT MAX(occurred_on) FROM events WHERE problem_uid='Q-A' AND is_public=1")[0]
        latest_link = one(db, "SELECT MAX(created_at) FROM archive_topic_link_changes WHERE problem_uid='Q-A'")[0]
    row = re.search(r'<a[^>]+data-problem-uid="Q-A".*?</a>', page.text, re.S)
    assert row is not None
    assert expected_title in row.group(0)
    assert f'<span class="staff-problems-mobile-label">关联楼层</span>{expected_count}</span>' in row.group(0)
    expected_activity = max(value for value in (latest_event, latest_link) if value)
    assert expected_activity in row.group(0)


def test_archive_detail_form_contract_csrf_and_invalid_target(client):
    form_login(client)
    page = client.get('/staff/problems/Q-A')
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    assert 'Q-A · 关联楼层' in page.text and 'Q-A · 时间线' in page.text
    assert '紧性假设是否还能省去' in page.text
    for field in ('linkCsrf', 'intentId', 'expectedVersion', 'reason', 'eventType', 'occurredOn',
                  'datePrecision', 'scope', 'statementRef', 'verificationStatus', 'sourceTitle',
                  'sourceHref', 'basisEventIds', 'supersedesId'):
        assert f'name="{field}"' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = one(db, "SELECT COUNT(*) FROM topic_problems WHERE problem_uid='Q-A'")[0]
    assert client.post('/staff/problems/Q-A/discussion-links', data={
        'topicId': '101', 'postNumber': '1',
    }).status_code == 403
    csrf = re.search(r'name="linkCsrf" value="([^"]+)"', page.text).group(1)
    missing = client.post('/staff/problems/Q-A/discussion-links', data={
        'linkCsrf': csrf, 'topicId': '999999', 'postNumber': '1',
    })
    assert missing.status_code == 404
    assert 'value="999999"' in missing.text and 'value="1"' in missing.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert one(db, "SELECT COUNT(*) FROM topic_problems WHERE problem_uid='Q-A'")[0] == before


def test_archive_withdraw_stale_correct_and_reason_history(client):
    form_login(client)
    before = client.get('/api/v1/problems/Q-A').json()
    page = client.get('/staff/problems/Q-A')
    card = re.search(r'<form[^>]+data-topic-id="102".*?</form>', page.text, re.S).group(0)
    csrf = re.search(r'name="linkCsrf" value="([^"]+)"', card).group(1)
    intent = re.search(r'name="intentId" value="([^"]+)"', card).group(1)
    withdrawn = client.post('/staff/problems/Q-A/discussion-links/102/actions', data={
        'linkCsrf': csrf, 'intentId': intent, 'expectedVersion': '1', 'action': 'withdraw',
        'reason': 'P35 撤回：原楼层失效',
    })
    assert withdrawn.status_code == 200
    assert '关联已撤回。' in withdrawn.text and 'P35 撤回：原楼层失效' in withdrawn.text
    assert all(link['topicId'] != 102 for link in client.get('/api/v1/problems/Q-A').json()['discussions'])
    stale = client.post('/staff/problems/Q-A/discussion-links/102/actions', data={
        'linkCsrf': csrf, 'intentId': 'p35-stale-restore', 'expectedVersion': '1', 'action': 'restore',
        'reason': 'P35 旧版本不得覆盖',
    })
    assert stale.status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert one(db, "SELECT state, version FROM archive_topic_link_state WHERE problem_uid='Q-A' AND topic_id=102") == ('withdrawn', 2)
    corrected = client.post('/staff/problems/Q-A/discussion-links/102/actions', data={
        'linkCsrf': csrf, 'intentId': 'p35-correct-floor', 'expectedVersion': '2', 'action': 'correct',
        'postNumber': '1', 'reason': 'P35 更正：绑定可用原楼层',
    })
    assert corrected.status_code == 200
    assert '关联楼层已更正。' in corrected.text and 'P35 更正：绑定可用原楼层' in corrected.text
    public = client.get('/api/v1/problems/Q-A').json()
    assert any(link['topicId'] == 102 and link['postNumber'] == 1 for link in public['discussions'])
    assert public['events'] == before['events'] and public['overallStatus'] == before['overallStatus']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute("SELECT action, old_post_number, new_post_number, reason FROM archive_topic_link_changes WHERE problem_uid='Q-A' AND topic_id=102 ORDER BY id").fetchall()
    assert [(row[0], row[1], row[2]) for row in rows] == [('withdraw', 3, 3), ('correct', 3, 1)]
    assert [row[3] for row in rows] == ['P35 撤回：原楼层失效', 'P35 更正：绑定可用原楼层']


def test_archive_event_source_and_invalid_input_remain_traceable(client):
    form_login(client)
    before = client.get('/api/v1/problems/Q-A').json()
    page = client.get('/staff/problems/Q-A')
    intent = re.search(r'action="/staff/problems/Q-A/events".*?name="intentId" value="([^"]+)"', page.text, re.S).group(1)
    payload = {
        'intentId': intent, 'eventType': 'author_claim', 'occurredOn': '2026-12-20',
        'datePrecision': 'day', 'scope': 'special_case', 'statementRef': 'Q-A 特例',
        'verificationStatus': 'submitted', 'sourceTitle': 'P35 合成来源',
        'sourceHref': '/sources/source-01', 'basisEventIds': '', 'supersedesId': '',
    }
    saved = client.post('/staff/problems/Q-A/events', data=payload)
    assert saved.status_code == 200
    assert 'P35 合成来源' in saved.text and 'Q-A 特例' in saved.text
    assert '已提交，待核验' in saved.text and 'href="/sources/source-01"' in saved.text
    after = client.get('/api/v1/problems/Q-A').json()
    assert after['overallStatus'] == before['overallStatus']
    invalid = client.post('/staff/problems/Q-A/events', data={
        **payload, 'intentId': 'p35-invalid-event', 'occurredOn': 'invalid',
    })
    assert invalid.status_code == 422
    assert 'P35 合成来源' in invalid.text and 'value="invalid"' in invalid.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert one(db, "SELECT COUNT(*) FROM events WHERE problem_uid='Q-A' AND occurred_on='invalid'")[0] == 0
