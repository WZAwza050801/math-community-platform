import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'pdf-preview.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'pdf-preview-test-only')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def upload(client, actor, intent, name, content):
    response = client.post('/api/v1/me/file-drafts/' + intent, params={'name': name},
                           headers={**actor, 'Content-Type': 'application/octet-stream'}, content=content)
    assert response.status_code == 200, response.text
    return response.json()['attachmentId']


def test_draft_pdf_viewer_requires_owner_and_expires_after_publication(client):
    author = login(client, 'qiao.bei@outside.example')
    other = login(client, 'wei.wei@campus.example')
    pdf = upload(client, author, 'pdf-viewer-draft-01', 'proof.pdf', b'%PDF-1.4\n%%EOF\n')
    text = upload(client, author, 'pdf-viewer-text-01', 'proof.tex', b'proof')
    path = f'/pdf-preview/draft/{pdf}'
    response = client.get(path, headers=author)
    assert response.status_code == 200
    assert 'private' in response.headers['cache-control'] and 'no-store' in response.headers['cache-control']
    assert "default-src 'none'" in response.headers['content-security-policy']
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert f'/api/v1/me/file-drafts/{pdf}/content' in response.text
    assert client.get(path, headers=other).status_code == 404
    assert client.get(path).status_code in (401, 404)
    assert client.get(f'/pdf-preview/draft/{text}', headers=author).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE attachment_uploads SET name=? WHERE id=?', ('<img src=x onerror=alert(1)>.pdf', pdf))
    escaped = client.get(path, headers=author)
    assert '<img src=x onerror=alert(1)>' not in escaped.text
    assert '&lt;img src=x onerror=alert(1)&gt;' in escaped.text
    assert "'unsafe-eval'" not in escaped.headers['content-security-policy']
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': 'PDF', 'attachmentIds': [pdf], 'intentId': 'pdf-viewer-publish-01'})
    assert posted.status_code == 200
    assert client.get(path, headers=author).status_code == 404
    assert client.get(f'/pdf-preview/public/{pdf}').status_code == 200


def test_public_pdf_viewer_obeys_reply_visibility_and_withdrawal(client):
    author = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'wei.wei@campus.example')
    staff = login(client, 's1@campus.example')
    pdf = upload(client, author, 'pdf-viewer-private-01', 'hidden.pdf', b'%PDF-1.4\n%%EOF\n')
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': f'[file](/api/v1/attachments/{pdf}/content) [replyview]秘密[/replyview]',
        'attachmentIds': [pdf], 'intentId': 'pdf-viewer-private-post-01'}).json()
    path = f'/pdf-preview/public/{pdf}'
    assert client.get(path).status_code == 404
    assert client.get(path, headers=reader).status_code == 404
    assert client.get(path, headers=author).status_code == 200
    assert client.get(path, headers=staff).status_code == 200
    assert client.get(path, headers={**author, 'x-demo-forum': 'down'}).status_code == 503
    assert 'no-store' in client.get(path).headers['cache-control']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='user-u'")
    reply = client.post('/api/v1/discussions/102/replies', headers=reader, json={
        'sourceMarkdown': '公开回复', 'intentId': 'pdf-viewer-unlock-01'})
    assert reply.status_code == 200 and reply.json()['state'] == 'published'
    assert client.get(path, headers=reader).status_code == 200
    assert f'/pdf-preview/public/{pdf}' in client.get('/discussions/102', headers=reader).text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE id=?", (reply.json()['postId'],))
    assert client.get(path, headers=reader).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE id=?", (posted['postId'],))
    assert client.get(path, headers=author).status_code == 404


def test_pdf_viewer_rejects_expired_drafts_and_non_pdf_files(client):
    author = login(client, 'qiao.bei@outside.example')
    pdf = upload(client, author, 'pdf-viewer-expiry-01', 'expires.pdf', b'%PDF-1.4\n%%EOF\n')
    text = upload(client, author, 'pdf-viewer-other-01', 'proof.tex', b'proof')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachment_uploads SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (pdf,))
    assert client.get(f'/pdf-preview/draft/{pdf}', headers=author).status_code == 404
    result = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '文本附件', 'attachmentIds': [text], 'intentId': 'pdf-viewer-other-post-01'})
    assert result.status_code == 200
    assert client.get(f'/pdf-preview/public/{text}').status_code == 404


def test_pending_reply_pdf_preview_follows_owner_and_staff_attachment_access(client):
    author = login(client, 'qiao.bei@outside.example')
    other = login(client, 'wei.wei@campus.example')
    staff = login(client, 's1@campus.example')
    pdf = upload(client, author, 'pending-pdf-upload-01', 'pending-proof.pdf', b'%PDF-1.4\n%%EOF\n')
    text = upload(client, author, 'pending-tex-upload-01', 'pending.tex', b'proof')
    result = client.post('/api/v1/discussions/105/replies', headers=author, json={
        'sourceMarkdown': 'Pending attachment', 'attachmentIds': [pdf, text], 'intentId': 'pending-pdf-post-01'})
    assert result.status_code == 200 and result.json()['state'] == 'pending'
    floor = result.json()['postNumber']
    own = f'/pdf-preview/own-reply/105/{floor}/{pdf}'
    review = f'/pdf-preview/staff-reply/105/{floor}/{pdf}'
    for path, actor, raw in [(own, author, f'/account/replies/105/{floor}/attachments/{pdf}'),
                             (review, staff, f'/staff/replies/105/{floor}/attachments/{pdf}')]:
        response = client.get(path, headers=actor)
        assert response.status_code == 200
        assert raw in response.text
        assert 'no-store' in response.headers['cache-control']
        assert "default-src 'none'" in response.headers['content-security-policy']
        assert client.get(raw, headers=actor).content.startswith(b'%PDF-')
    assert client.get(own).status_code == 401
    assert client.get(own, headers=other).status_code == 404
    assert client.get(review, headers=other).status_code == 403
    assert client.get(f'/pdf-preview/own-reply/{2**63}/{floor}/{pdf}', headers=author).status_code == 404
    assert client.get(f'/pdf-preview/own-reply/105/1/{pdf}', headers=author).status_code == 404
    assert client.get(f'/pdf-preview/own-reply/105/{floor}/{text}', headers=author).status_code == 404
    assert own in client.get('/account/posts', headers=author).text
    assert review in client.get('/staff/replies', headers=staff).text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE id=?", (result.json()['postId'],))
    assert client.get(own, headers=author).status_code == 404
    assert client.get(review, headers=staff).status_code == 404
def test_pending_reply_pdf_preview_rechecks_account_and_topic_visibility(client):
    author = login(client, 'qiao.bei@outside.example')
    staff = login(client, 's1@campus.example')
    pdf = upload(client, author, 'pending-pdf-private-01', 'restricted.pdf', b'%PDF-1.4\n%%EOF\n')
    result = client.post('/api/v1/discussions/105/replies', headers=author, json={
        'sourceMarkdown': 'Pending review', 'attachmentIds': [pdf], 'intentId': 'pending-pdf-private-01'}).json()
    own = f"/pdf-preview/own-reply/105/{result['postNumber']}/{pdf}"
    review = f"/pdf-preview/staff-reply/105/{result['postNumber']}/{pdf}"
    assert client.get(own, headers=author).status_code == 200
    assert client.get(review, headers=staff).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=105")
    assert client.get(own, headers=author).status_code == 404
    assert client.get(review, headers=staff).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='public' WHERE id=105")
        db.execute("UPDATE users SET roles='[]' WHERE email='s1@campus.example'")
    assert client.get(review, headers=staff).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET roles='[\"staff\"]' WHERE email='s1@campus.example'")
        db.execute("UPDATE users SET closed=1 WHERE email='qiao.bei@outside.example'")
    assert client.get(own, headers=author).status_code in (401, 404)
    assert client.get(review, headers=staff).status_code == 404


def test_pending_topic_pdf_author_and_staff_follow_review_lifecycle(client):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'wei.wei@campus.example')
    staff = login(client, 's1@campus.example')
    pdf = upload(client, author, 'topic-pdf-upload-01', 'topic-proof.pdf', b'%PDF-1.4\n%%EOF\n')
    text = upload(client, author, 'topic-tex-upload-01', 'topic.tex', b'proof')
    response = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': 'Pending PDF topic', 'sourceMarkdown': 'Proof',
        'attachmentIds': [pdf, text], 'intentId': 'topic-pdf-create-01'})
    assert response.status_code == 200 and response.json()['state'] == 'pending'
    topic = response.json()['topicId']
    own = f'/pdf-preview/own-topic/{topic}/{pdf}'
    review = f'/pdf-preview/staff-topic/{topic}/{pdf}'
    own_raw = f'/account/topics/{topic}/attachments/{pdf}'
    staff_raw = f'/staff/topics/{topic}/attachments/{pdf}'
    for path, raw, actor in [(own, own_raw, author), (review, staff_raw, staff)]:
        result = client.get(path, headers=actor)
        assert result.status_code == 200 and raw in result.text
        assert 'no-store' in result.headers['cache-control']
        assert client.get(raw, headers=actor).content.startswith(b'%PDF-')
    assert client.get(own).status_code == 401
    assert client.get(own, headers=other).status_code == 404
    assert client.get(review, headers=other).status_code == 403
    assert client.get(f'/pdf-preview/own-topic/{topic}/{text}', headers=author).status_code == 404
    assert client.get(f'/pdf-preview/own-topic/{2**63}/{pdf}', headers=author).status_code == 404
    assert own in client.get('/account/posts', headers=author).text
    assert review in client.get('/staff/topics', headers=staff).text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachments SET state='withdrawn' WHERE id=?", (pdf,))
    assert client.get(own, headers=author).status_code == 404
    assert client.get(review, headers=staff).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachments SET state='published' WHERE id=?", (pdf,))
        db.execute("UPDATE users SET roles='[]' WHERE email='s1@campus.example'")
    assert client.get(review, headers=staff).status_code == 403
    assert client.get(staff_raw, headers=staff).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET roles='[\"staff\"]' WHERE email='s1@campus.example'")
        db.execute("UPDATE users SET closed=1 WHERE email='lin.an@campus.example'")
    assert client.get(own, headers=author).status_code == 404
    assert client.get(own_raw, headers=author).status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET closed=0 WHERE email='lin.an@campus.example'")
    returned = client.post(f'/api/v1/staff/topics/{topic}/decision', headers=staff, json={
        'action': 'return', 'reason': 'Please revise', 'expectedVersion': 1, 'intentId': 'topic-pdf-return-01'})
    assert returned.status_code == 200 and returned.json()['state'] == 'needs_revision'
    assert client.get(own, headers=author).status_code == 200
    assert client.get(review, headers=staff).status_code == 404
    revised = client.post(f'/api/v1/discussions/{topic}/revisions', headers=author, json={
        'sourceMarkdown': 'Revised proof', 'expectedVersion': 2, 'intentId': 'topic-pdf-revise-01'})
    assert revised.status_code == 200
    assert client.get(review, headers=staff).status_code == 200
    approved = client.post(f'/api/v1/staff/topics/{topic}/decision', headers=staff, json={
        'action': 'approve', 'expectedVersion': 3, 'intentId': 'topic-pdf-approve-01'})
    assert approved.status_code == 200
    assert client.get(own, headers=author).status_code == 404
    assert client.get(review, headers=staff).status_code == 404
    assert client.get(f'/pdf-preview/public/{pdf}').status_code == 200
