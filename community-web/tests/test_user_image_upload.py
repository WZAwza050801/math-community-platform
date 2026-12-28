import io
import re
import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'images.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'image-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


def png(size=(8, 8), color='red'):
    info = PngImagePlugin.PngInfo()
    info.add_text('sensitive-note', 'should-not-be-published')
    result = io.BytesIO()
    Image.new('RGB', size, color).save(result, format='PNG', pnginfo=info)
    return result.getvalue()


def upload(client, headers, intent, data=None, media_type='image/png'):
    return client.post(f'/api/v1/me/attachment-drafts/{intent}',
                       headers={**headers, 'Content-Type': media_type}, content=png() if data is None else data)


def test_staff_can_review_pending_body_and_image_privately(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    image_id = upload(client, author, 'staff-image-stage-01').json()['attachmentId']
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '待审新问题',
        'sourceMarkdown': r'合成正文 <script>alert(1)</script> \(n^2\)',
        'topicKind': 'new_question', 'intentId': 'staff-review-body-01', 'attachmentIds': [image_id],
    }).json()
    topic_id = created['topicId']
    private_image = f'/staff/topics/{topic_id}/attachments/{image_id}'
    client.cookies.clear()
    assert client.get('/staff/topics').status_code == 403
    assert client.get(private_image).status_code in (401, 403)
    assert client.get(private_image, headers=author).status_code == 403
    page = client.get('/staff/topics', headers=staff)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert '待审新问题' in page.text and '合成正文' in page.text and '新问题' in page.text
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in page.text
    assert '<script>alert(1)</script>' not in page.text
    assert private_image in page.text
    image = client.get(private_image, headers=staff)
    assert image.status_code == 200 and image.headers['content-type'] == 'image/png'
    assert 'no-store' in image.headers['cache-control']
    assert image.headers['x-content-type-options'] == 'nosniff'
    assert client.get(f'/api/v1/attachments/{image_id}/content').status_code == 404
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    decision = {'action': 'approve', 'expectedVersion': '1', 'intentId': 'html-staff-review-01', 'reason': '核对'}
    assert client.post(f'/staff/topics/{topic_id}/decision', headers=staff, data=decision).status_code == 403
    assert client.get(private_image, headers=staff).status_code == 200
    assert client.post(f'/staff/topics/{topic_id}/decision', headers=staff,
                       data={**decision, 'csrf': csrf}, follow_redirects=False).status_code == 303
    assert client.get(private_image, headers=staff).status_code == 404
    new_staff = login(client, 's1@campus.example')
    new_page = client.get('/staff/topics', headers=new_staff)
    new_csrf = re.search(r'name="csrf" value="([^"]+)"', new_page.text).group(1)
    assert new_csrf != csrf
    assert client.post(f'/staff/topics/{topic_id}/decision', headers=new_staff,
                       data={**decision, 'csrf': new_csrf}, follow_redirects=False).status_code == 303


def test_pending_topic_image_is_private_then_published_and_sanitized(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    staged = upload(client, author, 'image-topic-stage-01')
    assert staged.status_code == 200, staged.text
    image_id = staged.json()['attachmentId']
    assert client.get(f'/api/v1/attachments/{image_id}/content').status_code == 404
    body = {'communityId': 'number-theory', 'title': '合成带图证明', 'sourceMarkdown': '原始证明正文。',
            'intentId': 'image-topic-submit-01', 'attachmentIds': [image_id]}
    created = client.post('/api/v1/discussions', headers=author, json=body)
    assert created.status_code == 200 and created.json()['state'] == 'pending'
    assert client.get(f'/api/v1/attachments/{image_id}/content').status_code == 404
    retry = client.post('/api/v1/discussions', headers=author, json=body)
    assert retry.status_code == 200 and retry.json() == created.json()
    topic_id = created.json()['topicId']
    approved = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'approve', 'expectedVersion': 1, 'intentId': 'image-topic-approve'})
    assert approved.status_code == 200, approved.text
    detail = client.get(f'/api/v1/discussions/{topic_id}').json()
    assert [item['id'] for item in detail['posts'][0]['attachments']] == [image_id]
    url = f'/api/v1/attachments/{image_id}/content'
    signed_in = client.get(url)
    assert signed_in.status_code == 200 and signed_in.headers['cache-control'] == 'private, no-store'
    client.cookies.clear()
    download = client.get(url)
    assert download.status_code == 200 and download.headers['content-type'] == 'image/png'
    assert download.headers['cache-control'] == 'no-store'
    assert b'should-not-be-published' not in download.content
    with Image.open(io.BytesIO(download.content)) as decoded:
        assert decoded.size == (8, 8) and 'sensitive-note' not in decoded.info
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=1", (topic_id,))
        db.commit()
    assert client.get(f'/api/v1/attachments/{image_id}/content').status_code == 404


def test_reply_attaches_image_to_correct_floor_and_retries_once(client):
    author = login(client, 'qiao.bei@outside.example')
    image_id = upload(client, author, 'image-reply-stage-01').json()['attachmentId']
    body = {'sourceMarkdown': '带图合成回复。', 'intentId': 'image-reply-submit-01',
            'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': '仍需紧性假设'},
            'attachmentIds': [image_id]}
    first = client.post('/api/v1/discussions/102/replies', headers=author, json=body)
    assert first.status_code == 200, first.text
    again = client.post('/api/v1/discussions/102/replies', headers=author, json=body)
    assert again.json() == first.json()
    posts = client.get('/api/v1/discussions/102').json()['posts']
    post = next(item for item in posts if item['postNumber'] == first.json()['postNumber'])
    assert [item['id'] for item in post['attachments']] == [image_id]
    assert client.get(f'/api/v1/attachments/{image_id}/content').status_code == 200


def test_upload_idempotency_and_account_ownership(client):
    first = login(client, 'lin.an@campus.example')
    second = login(client, 'qiao.bei@outside.example')
    original = upload(client, first, 'image-same-upload-01')
    assert original.status_code == 200
    repeated = upload(client, first, 'image-same-upload-01')
    assert repeated.status_code == 200 and repeated.json()['attachmentId'] == original.json()['attachmentId']
    assert upload(client, first, 'image-same-upload-01', png(color='blue')).status_code == 409
    image_id = original.json()['attachmentId']
    denied = client.post('/api/v1/discussions/102/replies', headers=second, json={
        'sourceMarkdown': '不应绑定别人的图片', 'intentId': 'image-other-account-01', 'attachmentIds': [image_id]})
    assert denied.status_code == 404
    assert client.delete(f'/api/v1/me/attachment-drafts/{image_id}', headers=second).status_code == 404
    assert client.get(f'/api/v1/attachments/{image_id}/content').status_code == 404


@pytest.mark.parametrize('data,media_type,status', [
    (b'', 'image/png', 422), (b'<svg>not-png</svg>', 'image/png', 422),
    (b'\x89PNG\r\n\x1a\ntruncated', 'image/png', 422), (b'x' * (2 * 1024 * 1024 + 1), 'image/png', 413),
    (b'%PDF-1.7', 'application/pdf', 415),
])
def test_invalid_or_unsupported_upload_is_rejected(client, data, media_type, status):
    author = login(client, 'lin.an@campus.example')
    assert upload(client, author, 'image-invalid-input', data, media_type).status_code == status


def test_oversized_decoded_image_and_unverified_user_are_rejected(client):
    author = login(client, 'lin.an@campus.example')
    assert upload(client, author, 'image-too-many-pixels', png(size=(3000, 3000))).status_code == 422
    unverified = login(client, 'wei.wei@campus.example')
    assert upload(client, unverified, 'image-unverified-01').status_code == 403
    client.cookies.clear()
    assert upload(client, {}, 'image-anonymous-01').status_code == 401


def test_website_image_can_be_attached_after_correcting_form_error(client):
    assert client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/discussions/102/reply?postNumber=3')
    assert page.headers['cache-control'] == 'private, no-store'
    csrf = re.search(r'data-image-csrf="([^"]+)"', page.text).group(1)
    assert upload(client, {}, 'image-cookie-no-csrf').status_code == 403
    staged = upload(client, {'X-CSRF-Token': csrf}, 'image-cookie-website')
    assert staged.status_code == 200
    image_id = staged.json()['attachmentId']
    form = {'postNumber': '3', 'excerpt': '不存在的引用片段', 'sourceMarkdown': '保留的图片回复',
            'intentId': 'image-web-reply-01', 'attachmentId': image_id, 'writeCsrf': csrf}
    invalid = client.post('/discussions/102/reply', data=form)
    assert invalid.status_code == 422
    assert image_id in invalid.text and '保留的图片回复' in invalid.text
    assert invalid.headers['cache-control'] == 'private, no-store'
    success = client.post('/discussions/102/reply', data={**form, 'excerpt': '仍需紧性假设'}, follow_redirects=False)
    assert success.status_code == 303
    posts = client.get('/api/v1/discussions/102').json()['posts']
    assert any(post['sourceMarkdown'] == '保留的图片回复' and
               [item['id'] for item in post['attachments']] == [image_id] for post in posts)


def test_website_compose_binds_staged_image(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/communities/number-theory/compose')
    csrf = re.search(r'data-image-csrf="([^"]+)"', page.text).group(1)
    staged = upload(client, {'X-CSRF-Token': csrf}, 'image-cookie-compose')
    image_id = staged.json()['attachmentId']
    submitted = client.post('/communities/number-theory/compose', data={'title': '本机图片证明',
        'problemUid': 'Q-A', 'sourceMarkdown': '带图正文', 'intentId': 'image-web-topic-01',
        'attachmentId': image_id, 'writeCsrf': csrf}, follow_redirects=False)
    assert submitted.status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT post_number FROM attachments WHERE id=?', (image_id,)).fetchone() == (1,)


def test_expired_or_reused_attachment_cannot_create_another_post(client):
    author = login(client, 'lin.an@campus.example')
    image_id = upload(client, author, 'image-expired-stage').json()['attachmentId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachment_uploads SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (image_id,))
        db.commit()
    body = {'sourceMarkdown': '过期图片不能发表', 'intentId': 'image-expired-reply', 'attachmentIds': [image_id]}
    assert client.post('/api/v1/discussions/102/replies', headers=author, json=body).status_code == 409
    other_id = upload(client, author, 'image-consumed-stage').json()['attachmentId']
    body = {'sourceMarkdown': '一次图片发表', 'intentId': 'image-consumed-reply', 'attachmentIds': [other_id]}
    assert client.post('/api/v1/discussions/102/replies', headers=author, json=body).status_code == 200
    assert client.post('/api/v1/discussions/102/replies', headers=author,
                       json={**body, 'intentId': 'image-second-reply'}).status_code == 409


def test_attachment_write_failure_rolls_back_post_and_consumption(client):
    author = login(client, 'lin.an@campus.example')
    image_id = upload(client, author, 'image-rollback-stage').json()['attachmentId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        before = db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0]
        db.execute("CREATE TRIGGER reject_user_image BEFORE INSERT ON attachments BEGIN SELECT RAISE(ABORT, 'failure'); END")
        db.commit()
    with pytest.raises(sqlite3.IntegrityError):
        client.post('/api/v1/discussions/102/replies', headers=author, json={
            'sourceMarkdown': '失败要回滚', 'intentId': 'image-rollback-reply', 'attachmentIds': [image_id]})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0] == before
        assert db.execute('SELECT consumed_topic FROM attachment_uploads WHERE id=?', (image_id,)).fetchone()[0] is None


def test_demo_upload_is_not_available_in_production(client):
    author = login(client, 'lin.an@campus.example')
    client.app.state.settings = replace(client.app.state.settings, env='production')
    assert upload(client, author, 'image-no-production').status_code == 404
