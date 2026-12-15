import re
import shutil
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'corrections.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-correction-test-secret')
    with TestClient(create_app()) as app:
        with sqlite3.connect(app.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET author_id=(SELECT forum_user_id FROM users WHERE email='lin.an@campus.example') WHERE topic_id=102 AND post_number=3")
            db.execute("UPDATE communities SET reply_premod=0 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
        yield app


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json()['token']}


def correction(text='更正后的合成正文', intent='correction-first'):
    return {'sourceMarkdown': text, 'reason': '补充假设', 'expectedVersion': 1, 'intentId': intent}


def test_author_correction_preserves_original_and_rechecks_evidence(client):
    author = login(client, 'lin.an@campus.example')
    verifier = login(client, 'r@campus.example')
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成原楼', 'sourceHref': '/discussions/102#post-3', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
        json={**base, 'eventType': 'independent_review', 'intentId': 'correction-evidence'}).json()['eventId']
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
        json={**base, 'eventType': 'overall_verification', 'affectsOverall': True, 'basisEventIds': [evidence],
              'intentId': 'correction-decision'})
    assert decision.json()['overallStatus'] == 'verified'
    original = next(p for p in client.get('/api/v1/discussions/102').json()['posts'] if p['postNumber'] == 3)
    body = correction()
    result = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json=body)
    assert result.status_code == 200, result.text
    assert result.json()['state'] == 'published' and result.json()['version'] == 2
    assert client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json=body).json() == result.json()
    changed = next(p for p in client.get('/api/v1/discussions/102').json()['posts'] if p['postNumber'] == 3)
    assert changed['sourceMarkdown'] == body['sourceMarkdown'] and changed['correctionCount'] == 1
    assert '已更正' in client.get('/discussions/102').text
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT source_markdown FROM post_versions WHERE post_id=? AND version=1', (original['postId'],)).fetchone()[0] == original['sourceMarkdown']
        assert db.execute("SELECT COUNT(*) FROM post_corrections WHERE post_id=? AND state='published'", (original['postId'],)).fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE body LIKE '%Q-A%总体核验依据%'").fetchone()[0] >= 1


def test_correction_rejects_wrong_author_stale_version_and_reused_intent(client):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    url = '/api/v1/discussions/102/posts/3/corrections'
    assert client.post(url, headers=other, json=correction()).status_code == 404
    assert client.post(url, headers=author, json={**correction(), 'expectedVersion': 7}).status_code == 409
    assert client.post(url, headers=author, json=correction()).status_code == 200
    assert client.post(url, headers=author, json=correction('不同正文')).status_code == 409
    assert client.post('/api/v1/discussions/102/posts/2/corrections', headers=author, json=correction()).status_code == 409
    assert client.post(url, headers=author, json=correction(intent='correction-stale')).status_code == 409


def test_premoderated_correction_is_private_until_review(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    body = correction(text='待审核的私有合成更正', intent='correction-pending')
    result = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json=body)
    assert result.status_code == 200 and result.json()['state'] == 'pending'
    assert body['sourceMarkdown'] not in client.get('/api/v1/discussions/102').text
    assert body['sourceMarkdown'] not in client.get('/discussions/102').text
    assert client.get('/api/v1/staff/corrections', headers=author).status_code == 403
    queue = client.get('/api/v1/staff/corrections', headers=staff).json()['items']
    assert any(item['correctionId'] == result.json()['correctionId'] and item['sourceMarkdown'] == body['sourceMarkdown'] for item in queue)
    review = {'action': 'approve', 'reason': '更正已核对', 'intentId': 'correction-approve'}
    route = f"/api/v1/staff/corrections/{result.json()['correctionId']}/decision"
    response = client.post(route, headers=staff, json=review)
    assert response.status_code == 200 and response.json()['state'] == 'published'
    assert body['sourceMarkdown'] in client.get('/api/v1/discussions/102').text
    assert client.get('/api/v1/me/corrections', headers=author).json()['items'][0]['reviewReason'] == '更正已核对'
    assert client.post(route, headers=staff, json=review).json() == response.json()


def test_website_correction_uses_shared_editor_without_attachment_controls(client):
    login(client, 'lin.an@campus.example')
    page = client.get('/discussions/102/posts/3/correct')
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    assert 'class="hx-shell correction-page"' in page.text
    assert '/static/redesign.css?v=correction-r1' in page.text
    assert '/static/editor-workspace.css' in page.text
    assert '/static/vendor/katex/katex.min.css' in page.text
    assert 'data-editor-math' in page.text and 'data-editor-workspace' in page.text
    assert 'data-editor-source' in page.text and 'data-content-preview' in page.text
    assert 'id="editor-rendered-preview"' in page.text
    assert 'data-correction-draft' in page.text
    assert '/static/correction-draft.js?v=correction-r8' in page.text
    receipt = re.search(r'<div\b[^>]*data-correction-receipt\b[^>]*>', page.text).group()
    assert 'role="status"' in receipt and 'aria-live="polite"' in receipt
    assert len(re.findall(r'<textarea\b[^>]*name="sourceMarkdown"', page.text)) == 1
    source = re.search(r'<textarea\b[^>]*name="sourceMarkdown"[^>]*>', page.text).group()
    reason = re.search(r'<textarea\b[^>]*name="reason"[^>]*>', page.text).group()
    assert re.search(r'\brequired\b', source) and 'maxlength="50000"' in source
    assert re.search(r'\brequired\b', reason) and 'maxlength="500"' in reason
    visual = re.search(r'<div\b[^>]*data-editor-visual\b[^>]*>', page.text).group()
    assert 'role="textbox"' in visual and 'aria-multiline="true"' in visual
    assert 'contenteditable="false"' in visual and 'hidden' in visual and 'name=' not in visual
    for name in ('writeCsrf', 'expectedVersion', 'intentId'):
        assert re.search(fr'<input\b[^>]*name="{name}"[^>]*value="[^"]+"', page.text)
    assert 'href="/discussions/102?postNumber=3#post-3"' in page.text
    assert 'data-image-upload' not in page.text
    assert 'name="attachmentId"' not in page.text
    assert 'file-upload.js' not in page.text


def test_correction_draft_node_harness_passes():
    if shutil.which('node') is None:
        pytest.skip('node 不在 PATH 中')
    result = subprocess.run(
        ['node', '--test', str(ROOT / 'tests' / 'test_correction_draft.cjs')],
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert '# fail 0' in result.stdout


def test_website_correction_prevents_session_switch_and_preserves_draft(client):
    login(client, 'lin.an@campus.example')
    assert '/discussions/102/posts/3/correct' in client.get('/discussions/102').text
    page = client.get('/discussions/102/posts/3/correct')
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    intent = re.search(r'name="intentId" value="([^"]+)"', page.text).group(1)
    data = {'sourceMarkdown': '保留的更正 <正文>', 'reason': '合成理由', 'expectedVersion': '1',
            'intentId': intent, 'writeCsrf': csrf}
    login(client, 'qiao.bei@outside.example')
    assert client.get('/discussions/102/posts/3/correct').status_code == 404
    rejected = client.post('/discussions/102/posts/3/correct', data=data)
    assert rejected.status_code == 403 and '保留的更正 &lt;正文&gt;' in rejected.text
    assert '合成理由' in rejected.text and rejected.headers['cache-control'] == 'private, no-store'
    assert 'class="hx-shell correction-error-page"' in rejected.text
    assert 'role="alert"' in rejected.text
    assert len(re.findall(r'<textarea\b[^>]*readonly', rejected.text)) == 2
    assert 'method="post"' not in rejected.text
    assert 'name="writeCsrf"' not in rejected.text
    assert 'name="expectedVersion"' not in rejected.text
    assert 'name="intentId"' not in rejected.text
    assert 'data-editor-workspace' not in rejected.text
    assert '请复制以下内容' in rejected.text
    login(client, 'lin.an@campus.example')
    new_csrf = re.search(r'name="writeCsrf" value="([^"]+)"', client.get('/discussions/102/posts/3/correct').text).group(1)
    result = client.post('/discussions/102/posts/3/correct', data={**data, 'writeCsrf': new_csrf}, follow_redirects=False)
    assert result.status_code == 303 and result.headers['location'] == '/account/corrections'
    assert '已发布' in client.get('/account/corrections').text
    assert '保留的更正 &lt;正文&gt;' in client.get('/discussions/102').text


def test_returned_correction_can_be_rewritten_and_does_not_leak(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    url = '/api/v1/discussions/102/posts/3/corrections'
    first = client.post(url, headers=author, json=correction('私有待审草稿', 'correction-return-01')).json()
    assert client.post(url, headers=author, json=correction('另一份草稿', 'correction-pending-02')).status_code == 409
    assert '私有待审草稿' not in client.get('/api/v1/me/corrections', headers=other).text
    assert '私有待审草稿' in client.get('/api/v1/me/corrections', headers=author).text
    assert client.get('/api/v1/staff/corrections', headers=staff).headers['cache-control'] == 'private, no-store'
    route = f"/api/v1/staff/corrections/{first['correctionId']}/decision"
    assert client.post(route, headers=staff, json={'action': 'return', 'intentId': 'return-no-reason'}).status_code == 422
    result = client.post(route, headers=staff, json={'action': 'return', 'reason': '请补条件', 'intentId': 'correction-return-decision'})
    assert result.status_code == 200 and result.json()['state'] == 'returned'
    mine = client.get('/api/v1/me/corrections', headers=author).json()['items'][0]
    assert mine['reviewReason'] == '请补条件' and mine['sourceMarkdown'] == '私有待审草稿'
    assert '私有待审草稿' not in client.get('/discussions/102').text
    second = client.post(url, headers=author, json=correction('补充条件的更正', 'correction-return-02'))
    assert second.status_code == 200 and second.json()['state'] == 'pending'
    assert '私有待审草稿' not in client.get('/staff/corrections').text  # cookie belongs to another non-staff user


def test_concurrent_review_only_publishes_once_and_rechecks_withdrawal(client):
    author = login(client, 'lin.an@campus.example')
    staff1 = login(client, 's1@campus.example')
    staff2 = login(client, 's2@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    url = '/api/v1/discussions/102/posts/3/corrections'
    pending = client.post(url, headers=author, json=correction(intent='correction-concurrent')).json()
    route = f"/api/v1/staff/corrections/{pending['correctionId']}/decision"
    def approve(args):
        headers, intent = args
        return client.post(route, headers=headers, json={'action': 'approve', 'intentId': intent}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(approve, [(staff1, 'correction-review-1'), (staff2, 'correction-review-2')]))
    assert statuses == [200, 409]
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM post_versions WHERE post_id=(SELECT id FROM posts WHERE topic_id=102 AND post_number=3)").fetchone()[0] == 1
    pending = client.post(url, headers=author, json={**correction('第二版', 'correction-withdrawn'), 'expectedVersion': 2}).json()
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    route = f"/api/v1/staff/corrections/{pending['correctionId']}/decision"
    assert client.post(route, headers=staff1, json={'action': 'approve', 'intentId': 'correction-withdraw-review'}).status_code == 409
    assert '第二版' not in client.get('/api/v1/discussions/102').text


def test_correction_updates_quote_without_disclosing_old_excerpt(client):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    source = next(p for p in client.get('/api/v1/discussions/102').json()['posts'] if p['postNumber'] == 3)
    excerpt = source['sourceMarkdown'][:8]
    quoted = client.post('/api/v1/discussions/102/replies', headers=other, json={
        'sourceMarkdown': '合成引用回复', 'intentId': 'correction-quoted-reply',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': excerpt}})
    assert quoted.status_code == 200 and quoted.json()['state'] == 'published'
    changed = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author,
                          json=correction('更正后的合成正文，保留片段：' + excerpt, 'correction-quote-source'))
    assert changed.status_code == 200
    posts = client.get('/api/v1/discussions/102').json()['posts']
    quote = next(p for p in posts if p['postNumber'] == quoted.json()['postNumber'])['quoteRef']
    assert quote['sourceChanged'] is True and quote['excerpt'] is None and quote['postNumber'] == 3


def test_staff_cannot_approve_own_pending_correction(client):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET author_id=(SELECT forum_user_id FROM users WHERE email='s1@campus.example') WHERE topic_id=102 AND post_number=3")
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    pending = client.post('/api/v1/discussions/102/posts/3/corrections', headers=staff,
                          json=correction(intent='correction-staff-own')).json()
    route = f"/api/v1/staff/corrections/{pending['correctionId']}/decision"
    assert client.post(route, headers=staff, json={'action': 'approve', 'intentId': 'correction-self-review'}).status_code == 403


def test_opening_post_respects_topic_not_reply_moderation(client):
    author = login(client, 'lin.an@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET author_id=(SELECT forum_user_id FROM users WHERE email='lin.an@campus.example') WHERE topic_id=102 AND post_number=1")
        db.execute("UPDATE communities SET topic_premod=1, reply_premod=0 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    result = client.post('/api/v1/discussions/102/posts/1/corrections', headers=author,
                         json=correction('主楼更正待审', 'correction-opening-post'))
    assert result.status_code == 200 and result.json()['state'] == 'pending'
    assert '主楼更正待审' not in client.get('/api/v1/discussions/102').text


def test_cookie_correction_requires_csrf_and_staff_page_is_private(client):
    author = login(client, 'lin.an@campus.example')
    page = client.get('/discussions/102/posts/3/correct')
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    url = '/api/v1/discussions/102/posts/3/corrections'
    body = correction(intent='correction-cookie-csrf')
    assert client.post(url, json=body).status_code == 403
    assert client.post(url, headers={'X-CSRF-Token': 'incorrect'}, json=body).status_code == 403
    result = client.post(url, headers={'X-CSRF-Token': csrf}, json=body)
    assert result.status_code == 200
    assert client.post(url, headers=author, json=body).json() == result.json()
    assert client.get('/staff/corrections').status_code == 403
    staff = login(client, 's1@campus.example')
    page = client.get('/staff/corrections')
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    assert client.get('/api/v1/staff/corrections', headers=staff).headers['cache-control'] == 'private, no-store'


def test_pending_correction_does_not_invalidate_evidence_until_approved(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    verifier = login(client, 'r@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    base = {'occurredOn': '2026', 'datePrecision': 'year', 'scope': 'overall', 'statementRef': 'Q-A',
            'sourceTitle': '合成原楼', 'sourceHref': '/discussions/102#post-3', 'verificationStatus': 'accepted'}
    evidence = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
        json={**base, 'eventType': 'independent_review', 'intentId': 'pending-correction-evidence'}).json()['eventId']
    decision = client.post('/api/v1/staff/problems/Q-A/events', headers=verifier,
        json={**base, 'eventType': 'overall_verification', 'affectsOverall': True,
              'basisEventIds': [evidence], 'intentId': 'pending-correction-decision'})
    assert decision.json()['overallStatus'] == 'verified'
    pending = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author,
                          json=correction(intent='pending-evidence-change')).json()
    assert pending['state'] == 'pending'
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'verified'
    route = f"/api/v1/staff/corrections/{pending['correctionId']}/decision"
    assert client.post(route, headers=staff, json={'action': 'approve', 'intentId': 'pending-evidence-approve'}).status_code == 200
    assert client.get('/api/v1/problems/Q-A').json()['overallStatus'] == 'pending_verification'
    notices = client.get('/api/v1/me/notifications', headers=verifier).json()['items']
    assert any('Q-A 的总体核验依据' in item['body'] for item in notices)


def test_correction_receipt_is_private_targeted_and_tracks_review(client):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    assert client.get('/api/v1/capabilities').json()['postCorrection'] is True
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    body = correction('私有正文，不应进入回执', 'correction-receipt-check')
    pending = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json=body).json()
    url = '/api/v1/me/submissions/correction/' + body['intentId']
    receipt = client.get(url, headers=author)
    assert receipt.headers['cache-control'] == 'private, no-store'
    assert receipt.json() == {'found': True, 'kind': 'correction', 'correctionId': pending['correctionId'],
                              'topicId': 102, 'postNumber': 3, 'state': 'pending', 'version': 1}
    assert body['sourceMarkdown'] not in receipt.text
    assert client.get(url, headers=other).json() == {'found': False}
    review = f"/api/v1/staff/corrections/{pending['correctionId']}/decision"
    assert client.post(review, headers=staff, json={'action': 'approve', 'intentId': 'receipt-review-01'}).status_code == 200
    current = client.get(url, headers=author).json()
    assert current['state'] == 'published' and current['version'] == 2
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM post_corrections WHERE id=?', (pending['correctionId'],))
    unavailable = client.get(url, headers=author).json()
    assert unavailable == {'found': True, 'kind': 'correction', 'correctionId': pending['correctionId'],
                           'topicId': 102, 'postNumber': 3, 'state': 'unavailable'}
