from contextlib import closing
import hashlib
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from test_trial_corrections import editions as trial_editions, submit as submit_trial_correction


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'correction-review.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'correction-review-web-isolated-test')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        with closing(sqlite3.connect(instance.app.state.settings.db_path)) as conn:
            conn.execute("UPDATE posts SET author_id=(SELECT forum_user_id FROM users WHERE email='lin.an@campus.example') WHERE topic_id=102 AND post_number=3")
            conn.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
            conn.commit()
        yield instance


def bearer_login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def web_login(client, email='s1@campus.example'):
    client.cookies.clear()
    response = client.post('/login', data={'email': email, 'password': 'fixture-password'},
                           follow_redirects=False)
    assert response.status_code == 303


def post_record(client):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            'SELECT state,version,source_markdown FROM posts WHERE topic_id=102 AND post_number=3').fetchone()
    assert row is not None
    return dict(row)


def create_pending(client, marker, email='lin.an@campus.example'):
    original = post_record(client)
    client.cookies.clear()
    author = bearer_login(client, email)
    response = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json={
        'sourceMarkdown': f'{marker}\n\n更正后的合成正文，含 \\(n^2\\)。',
        'reason': f'{marker} 的作者说明',
        'expectedVersion': original['version'],
        'intentId': 'p32-create-' + hashlib.sha256(marker.encode('utf-8')).hexdigest()[:16],
    })
    assert response.status_code == 200, response.text
    assert response.json()['state'] == 'pending'
    client.cookies.clear()
    assert post_record(client) == original
    return response.json(), original


def correction_record(client, correction_id):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute('''SELECT state,review_reason,source_markdown,expected_version
            FROM post_corrections WHERE id=?''', (correction_id,)).fetchone()
    assert row is not None
    return dict(row)


def review_fields(page, correction_id):
    match = re.search(
        rf'<form[^>]*action="/staff/corrections/{correction_id}/decision"[^>]*>(.*?)</form>',
        page.text, re.S)
    assert match is not None, page.text
    fields = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', match.group(1)))
    assert set(fields) == {'csrf', 'intentId'}
    assert fields['csrf'] and fields['intentId']
    return fields


def pending_count(client):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM post_corrections WHERE state='pending'").fetchone()[0]


def test_page_permissions_real_count_csrf_and_problem_queue_capability(client):
    created, original = create_pending(client, 'P32 权限与数量')
    correction_id = created['correctionId']

    client.cookies.clear()
    assert client.get('/staff/corrections').status_code == 401
    member = bearer_login(client, 'qiao.bei@outside.example')
    client.cookies.clear()
    assert client.get('/staff/corrections', headers=member).status_code == 403

    web_login(client)
    page = client.get('/staff/corrections')
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'private, no-store'
    assert '站务' in page.text and '楼层更正' in page.text
    assert '作者对自己楼层提交的更正。通过后楼层内容更新并保留更正记录。' in page.text
    expected_count = pending_count(client)
    assert re.search(rf'class="staff-correction-count"[^>]*>\s*<strong>{expected_count}</strong> 条待审更正', page.text)
    assert 'P32 权限与数量' in page.text and 'P32 权限与数量 的作者说明' in page.text
    assert f"更正基于原楼版本 {original['version']}" in page.text
    # 普通演示应用没有安装题卡发布队列，不得展示必然 404 的入口。
    assert 'href="/staff/problem-corrections"' not in page.text
    textarea = re.search(r'<textarea name="reason"[^>]*>', page.text).group(0)
    assert 'required' not in textarea and '退回时写明需要修改的地方' in textarea

    problem_queue = client.get('/staff/problem-corrections')
    assert problem_queue.status_code == 404
    assert 'P32 权限与数量' not in problem_queue.text

    fields = review_fields(page, correction_id)
    denied = client.post(f'/staff/corrections/{correction_id}/decision', data={
        'intentId': fields['intentId'], 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert denied.status_code == 403
    assert correction_record(client, correction_id)['state'] == 'pending'
    assert post_record(client) == original


def test_trial_release_page_has_working_separate_problem_queue(trial_editions):
    client, _ = trial_editions
    receipt = submit_trial_correction(client)
    case_id = receipt.rsplit('/', 1)[-1]
    client.cookies.set('session', 'staff')

    page = client.get('/staff/corrections')
    assert page.status_code == 200
    assert 'href="/staff/problem-corrections"' in page.text
    assert case_id not in page.text
    queue = client.get('/staff/problem-corrections')
    assert queue.status_code == 200
    assert '题卡纠错队列' in queue.text and case_id in queue.text
    assert '/staff/problem-corrections/' + case_id not in page.text


def test_web_approve_allows_empty_reason_and_archives_original(client):
    created, original = create_pending(client, 'P32 空说明通过')
    correction_id = created['correctionId']
    web_login(client)
    fields = review_fields(client.get('/staff/corrections'), correction_id)

    approved = client.post(f'/staff/corrections/{correction_id}/decision', data={
        **fields, 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert approved.status_code == 303
    assert approved.headers['location'] == '/staff/corrections'
    correction = correction_record(client, correction_id)
    changed = post_record(client)
    assert correction['state'] == 'published' and correction['review_reason'] is None
    assert changed['version'] == original['version'] + 1
    assert 'P32 空说明通过' in changed['source_markdown']
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        archived = conn.execute('''SELECT source_markdown FROM post_versions
            WHERE post_id=(SELECT id FROM posts WHERE topic_id=102 AND post_number=3) AND version=?''',
            (original['version'],)).fetchone()
    assert archived is not None and archived[0] == original['source_markdown']
    queue = client.get('/staff/corrections')
    assert 'P32 空说明通过' not in queue.text
    remaining = pending_count(client)
    assert re.search(rf'class="staff-correction-count"[^>]*>\s*<strong>{remaining}</strong> 条待审更正', queue.text)


def test_web_return_requires_reason_and_preserves_original(client):
    created, original = create_pending(client, 'P32 退回说明')
    correction_id = created['correctionId']
    web_login(client)
    fields = review_fields(client.get('/staff/corrections'), correction_id)

    missing = client.post(f'/staff/corrections/{correction_id}/decision', data={
        **fields, 'action': 'return', 'reason': '  ',
    }, follow_redirects=False)
    assert missing.status_code == 422
    assert missing.headers['cache-control'] == 'private, no-store'
    assert '退回时请填写理由' in missing.text
    assert 'staff-correction-count' not in missing.text
    assert correction_record(client, correction_id)['state'] == 'pending'
    assert post_record(client) == original

    returned = client.post(f'/staff/corrections/{correction_id}/decision', data={
        **fields, 'action': 'return', 'reason': '请补充更正依据。',
    }, follow_redirects=False)
    assert returned.status_code == 303
    assert returned.headers['location'] == '/staff/corrections'
    correction = correction_record(client, correction_id)
    assert correction['state'] == 'returned' and correction['review_reason'] == '请补充更正依据。'
    assert post_record(client) == original


def test_staff_cannot_review_own_correction_from_web_form(client):
    with closing(sqlite3.connect(client.app.state.settings.db_path)) as conn:
        conn.execute("UPDATE posts SET author_id=(SELECT forum_user_id FROM users WHERE email='s1@campus.example') WHERE topic_id=102 AND post_number=3")
        conn.commit()
    created, original = create_pending(client, 'P32 自我审核', email='s1@campus.example')
    correction_id = created['correctionId']
    web_login(client)
    fields = review_fields(client.get('/staff/corrections'), correction_id)

    denied = client.post(f'/staff/corrections/{correction_id}/decision', data={
        **fields, 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert denied.status_code == 403
    assert '不能审核自己的更正' in denied.text
    assert correction_record(client, correction_id)['state'] == 'pending'
    assert post_record(client) == original


def test_stale_second_page_cannot_overwrite_first_return(client):
    created, original = create_pending(client, 'P32 双页面旧操作')
    correction_id = created['correctionId']
    web_login(client)
    first = review_fields(client.get('/staff/corrections'), correction_id)
    second = review_fields(client.get('/staff/corrections'), correction_id)
    assert first['intentId'] != second['intentId']

    returned = client.post(f'/staff/corrections/{correction_id}/decision', data={
        **first, 'action': 'return', 'reason': '第一次退回保持不变。',
    }, follow_redirects=False)
    assert returned.status_code == 303
    expected = correction_record(client, correction_id)
    assert expected['state'] == 'returned' and expected['review_reason'] == '第一次退回保持不变。'

    stale = client.post(f'/staff/corrections/{correction_id}/decision', data={
        **second, 'action': 'approve', 'reason': '',
    }, follow_redirects=False)
    assert stale.status_code == 409
    assert stale.headers['cache-control'] == 'private, no-store'
    assert '这份更正已经处理或不可用' in stale.text
    assert correction_record(client, correction_id) == expected
    assert post_record(client) == original
