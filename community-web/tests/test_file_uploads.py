import io
import json
import re
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from site_app.db import connect, init_db, seed_demo
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'files.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'file-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    data = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'}).json()
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + data['token']}


def upload(client, headers, intent, name, data):
    return client.post('/api/v1/me/file-drafts/' + intent, params={'name': name},
                       headers={**headers, 'Content-Type': 'application/octet-stream'}, content=data)


def png():
    out = io.BytesIO()
    Image.new('RGB', (8, 8), 'blue').save(out, format='PNG')
    return out.getvalue()


def archive(docx=False):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as file:
        if docx:
            file.writestr('[Content_Types].xml', '<Types/>')
            file.writestr('_rels/.rels', '<Relationships/>')
            file.writestr('word/document.xml', '<document>示例</document>')
        else:
            file.writestr('example.tex', r'\(x^2\)')
    return out.getvalue()


@pytest.mark.parametrize(('name', 'data', 'content_type'), [
    ('图.png', png(), 'image/png'),
    ('证明.pdf', b'%PDF-1.4\n%%EOF\n', 'application/pdf'),
    ('论文.docx', archive(True), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
    ('证明.tex', '\\(x^2\\) 中文'.encode(), 'text/plain'),
    ('代码.py', b'print(1)\n', 'text/plain'),
    ('资料.zip', archive(), 'application/zip'),
])
def test_upload_publish_download_and_content_disposition(client, name, data, content_type):
    author = login(client, 'lin.an@campus.example')
    uploaded = upload(client, author, 'file-types-001', name, data)
    assert uploaded.status_code == 200, uploaded.text
    item = uploaded.json()
    assert item['name'] == name and item['mediaType'] == content_type
    assert client.get('/api/v1/attachments/' + item['attachmentId'] + '/content').status_code == 404
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '多格式文件样例', 'intentId': 'file-submit-types-001', 'attachmentIds': [item['attachmentId']]})
    assert posted.status_code == 200, posted.text
    post = next(p for p in client.get('/api/v1/discussions/102').json()['posts'] if p['postNumber'] == posted.json()['postNumber'])
    assert post['attachments'][0]['name'] == name
    response = client.get(post['attachments'][0]['contentPath'])
    assert response.status_code == 200 and response.headers['content-type'].startswith(content_type)
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['content-disposition'].startswith('inline' if content_type.startswith('image/') or content_type == 'application/pdf' else 'attachment')


@pytest.mark.parametrize(('name', 'data'), [
    ('坏图.png', b'<svg/>'), ('伪造.pdf', b'not pdf'), ('伪造.docx', archive()),
    ('程序.exe', b'executable'), ('../escape.txt', b'abc'),
    ('bad.zip', b'PK\x03\x04broken'), ('binary.tex', b'\x00\x01'),
])
def test_rejects_unsafe_or_mismatched_files(client, name, data):
    author = login(client, 'lin.an@campus.example')
    assert upload(client, author, 'file-reject-0001', name, data).status_code in (415, 422)


def test_size_limit_retry_ownership_and_reply_visibility(client):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    data = b'a' * (20 * 1024 * 1024)
    first = upload(client, author, 'file-size-boundary-01', 'big.txt', data)
    assert first.status_code == 200, first.text
    assert upload(client, author, 'file-size-boundary-01', 'big.txt', data).json() == first.json()
    assert upload(client, author, 'file-too-large-001', 'big.txt', data + b'a').status_code == 413
    assert upload(client, author, 'file-size-boundary-01', 'other.txt', data).status_code == 409
    file_id = first.json()['attachmentId']
    assert client.delete('/api/v1/me/file-drafts/' + file_id, headers=other).status_code == 404
    denied = client.post('/api/v1/discussions/102/replies', headers=other, json={
        'sourceMarkdown': '不能绑定其他人的文件', 'intentId': 'file-other-owner-01', 'attachmentIds': [file_id]})
    assert denied.status_code == 404
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '公开 [replyview]受限附件[/replyview]', 'intentId': 'file-visibility-01', 'attachmentIds': [file_id]})
    assert posted.status_code == 200
    path = '/api/v1/attachments/' + file_id + '/content'
    assert client.get(path).status_code == 404
    assert client.get(path, headers=author).content == data


def test_multiple_web_attachments_and_private_image_preview(client):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    image = upload(client, author, 'web-image-upload-01', '图.png', png()).json()
    text = upload(client, author, 'web-text-upload-01', '证明.tex', b'proof').json()
    image_id = image['attachmentId']
    private_path = '/api/v1/me/file-drafts/' + image_id + '/content'
    assert client.get(private_path).status_code == 401
    assert client.get(private_path, headers=other).status_code == 404
    assert client.get(private_path, headers=author).status_code == 200
    path = '/api/v1/attachments/' + image_id + '/content'
    source = f'正文 ![图]({path})'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source}).json()
    assert f'src="{path}"' in preview['html']
    page = client.get('/discussions/102/reply', headers=author)
    csrf = re.search(r'data-image-csrf="([^"]+)"', page.text).group(1)
    entries = [dict(id=item['attachmentId'], name=item['name'], mediaType=item['mediaType']) for item in (image, text)]
    response = client.post('/discussions/102/reply', headers=author, data={
        'sourceMarkdown': source, 'intentId': 'web-file-multiple-01', 'writeCsrf': csrf,
        'attachmentIdsJson': json.dumps(entries, ensure_ascii=False)}, follow_redirects=False)
    assert response.status_code == 303, response.text
    post = next(p for p in client.get('/api/v1/discussions/102').json()['posts'] if p['sourceMarkdown'] == source)
    assert {item['id'] for item in post['attachments']} == {item['attachmentId'] for item in (image, text)}
    assert client.get(path).status_code == 200
    assert client.get(private_path, headers=author).status_code == 404


@pytest.mark.parametrize(('name', 'data', 'content_type', 'disposition'), [
    ('草稿.pdf', b'%PDF-1.4\n%%EOF\n', 'application/pdf', 'inline'),
    ('草稿.tex', b'proof text', 'text/plain', 'attachment'),
    ('草稿.docx', archive(True), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'attachment'),
    ('草稿.zip', archive(), 'application/zip', 'attachment'),
])
def test_staged_file_preview_is_private_until_published(client, name, data, content_type, disposition):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    staged = upload(client, author, 'staged-preview-001', name, data)
    assert staged.status_code == 200
    file_id = staged.json()['attachmentId']
    path = '/api/v1/me/file-drafts/' + file_id + '/content'
    assert client.get(path).status_code == 401
    assert client.get(path, headers=other).status_code == 404
    response = client.get(path, headers=author)
    assert response.status_code == 200 and response.content == data
    assert response.headers['content-type'].startswith(content_type)
    assert response.headers['content-disposition'].startswith(disposition)
    assert response.headers['cache-control'] == 'private, no-store'
    assert response.headers['content-security-policy'] == 'sandbox'
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['cross-origin-resource-policy'] == 'same-origin'
    published = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '附件预览后发表', 'intentId': 'staged-preview-publish-01', 'attachmentIds': [file_id]})
    assert published.status_code == 200
    assert client.get(path, headers=author).status_code == 404
    assert client.get('/api/v1/attachments/' + file_id + '/content').content == data


def test_expired_staged_file_cannot_be_previewed(client):
    author = login(client, 'lin.an@campus.example')
    staged = upload(client, author, 'staged-preview-expired-01', '草稿.pdf', b'%PDF-1.4\n%%EOF\n').json()
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachment_uploads SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (staged['attachmentId'],))
    response = client.get('/api/v1/me/file-drafts/' + staged['attachmentId'] + '/content', headers=author)
    assert response.status_code == 404


def test_migrate_legacy_attachments_without_losing_rows(tmp_path):
    path = tmp_path / 'old.sqlite'
    init_db(path)
    with connect(path) as db:
        db.execute('DROP TABLE attachments')
        db.execute('DROP TABLE attachment_uploads')
        db.execute("""CREATE TABLE attachments (
          id TEXT PRIMARY KEY, topic_id INTEGER NOT NULL, post_number INTEGER NOT NULL, name TEXT NOT NULL,
          media_type TEXT NOT NULL CHECK(media_type IN ('image/png','application/pdf')),
          content BLOB NOT NULL CHECK(length(content)<=2097152), state TEXT NOT NULL,
          FOREIGN KEY(topic_id,post_number) REFERENCES posts(topic_id,post_number))""")
        db.execute("""CREATE TABLE attachment_uploads (
          id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, intent_id TEXT NOT NULL, body_hash TEXT NOT NULL,
          content BLOB CHECK(content IS NULL OR length(content)<=2097152), created_at TEXT NOT NULL,
          expires_at TEXT NOT NULL, consumed_topic INTEGER, consumed_post INTEGER, UNIQUE(actor_id,intent_id))""")
        seed_demo(db)
        db.execute("INSERT INTO attachment_uploads (id,actor_id,intent_id,body_hash,content,created_at,expires_at) VALUES ('img-0123456789abcdef0123456789abcdef','user-a','legacy-intent','hash',x'0102','2026','9999')")
        before = [tuple(row) for row in db.execute('SELECT id, name, media_type, content FROM attachments ORDER BY id')]
    init_db(path)
    with connect(path) as db:
        assert [tuple(row) for row in db.execute('SELECT id, name, media_type, content FROM attachments ORDER BY id')] == before
        legacy = db.execute("SELECT content,media_type FROM attachment_uploads WHERE intent_id='legacy-intent'").fetchone()
        assert bytes(legacy['content']) == b'\x01\x02' and legacy['media_type'] == 'image/png'
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
