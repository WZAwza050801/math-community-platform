"""HT attachment checks using disposable fixtures, direct ASGI chunks and no network.

PDF cases check server authorization only; no browser/PDF rendering is exercised.
Bilibili cases check rendered fallback HTML, without contacting the external site.
"""
import hashlib
import sqlite3
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlsplit

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient

from site_app.config import Settings
from site_app.file_uploads import MAX_FILE_BYTES
from site_app.main import create_app
from site_app.textutil import parse_blocks, render_blocks
import site_app.writes as writes


LIMIT = 20 * 1024 * 1024


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Explicit settings prevent an inherited database/secret from being selected.
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '0')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', '')
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', '')
    monkeypatch.setenv('PROBLEM_RESEARCH_ROLE_GUARD', '1')
    settings = Settings(env='test', db_path=tmp_path / 'attachment-ht.sqlite',
                        demo_fixtures=True, session_secret='ht-synthetic-test-only',
                        public_origin='http://testserver')
    with TestClient(create_app(settings)) as instance:
        assert instance.app.state.settings.db_path.parent == tmp_path
        assert instance.app.state.public_catalog_port is None
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={
        'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def upload(client, actor, intent, name, content):
    return client.post('/api/v1/me/file-drafts/' + intent, params={'name': name},
                       headers={**actor, 'Content-Type': 'application/octet-stream'}, content=content)


def staged_snapshot(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        return db.execute('SELECT id,actor_id,intent_id,body_hash,length(content),'
                          'consumed_topic,consumed_post FROM attachment_uploads ORDER BY id').fetchall()


def chunked_upload(client, actor, intent, name, chunks):
    """Bypass HTTPX body coalescing and deliver one ASGI event per supplied chunk."""
    path = '/api/v1/me/file-drafts/' + intent
    query = urlencode({'name': name}).encode('ascii')
    headers = [(b'host', b'testserver'), (b'content-type', b'application/octet-stream'),
               (b'authorization', actor['Authorization'].encode('ascii'))]
    assert not any(key == b'content-length' for key, _ in headers)
    scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'},
             'http_version': '1.1', 'method': 'POST', 'scheme': 'http', 'path': path,
             'raw_path': path.encode('ascii'), 'query_string': query, 'root_path': '',
             'headers': headers, 'client': ('testclient', 50000), 'server': ('testserver', 80)}
    delivered, messages = [], []

    async def invoke():
        index = 0

        async def receive():
            nonlocal index
            if index == len(chunks):
                # Keep the connection alive until the response completes; no fake disconnect.
                await anyio.sleep_forever()
            chunk = chunks[index]
            index += 1
            more = index < len(chunks)
            delivered.append((len(chunk), more))
            return {'type': 'http.request', 'body': chunk, 'more_body': more}

        async def send(message):
            messages.append(message)

        with anyio.fail_after(20):
            await client.app(scope, receive, send)

    client.portal.call(invoke)
    starts = [message for message in messages if message['type'] == 'http.response.start']
    assert len(starts) == 1
    bodies = [message for message in messages if message['type'] == 'http.response.body']
    assert bodies and not bodies[-1].get('more_body', False)
    response = httpx.Response(starts[0]['status'], headers=starts[0]['headers'],
                              content=b''.join(message.get('body', b'') for message in bodies))
    return response, delivered


@pytest.mark.parametrize('extra', [0, 1], ids=['exact-20-MiB', '20-MiB-plus-one'])
def test_asgi_chunks_without_content_length_enforce_cumulative_limit_and_retry(client, monkeypatch, extra):
    assert MAX_FILE_BYTES == LIMIT == 20971520
    actor = login(client, 'lin.an@campus.example')
    before = staged_snapshot(client)
    original = writes.validate_file
    validated = []

    def record_validation(name, raw):
        validated.append((name, len(raw)))
        return original(name, raw)

    monkeypatch.setattr(writes, 'validate_file', record_validation)
    chunks = [b'a' * (3 * 1024 * 1024), b'b' * (5 * 1024 * 1024),
              b'c' * (12 * 1024 * 1024)]
    if extra:
        chunks.append(b'd')
    intent = 'ht-asgi-boundary-01'
    response, delivered = chunked_upload(client, actor, intent, 'boundary.txt', chunks)
    assert delivered == [(len(chunk), index < len(chunks) - 1)
                         for index, chunk in enumerate(chunks)]
    assert sum(size for size, _ in delivered) == LIMIT + extra
    if not extra:
        assert response.status_code == 200, response.text
        assert validated == [('boundary.txt', LIMIT)]
        assert len(staged_snapshot(client)) == len(before) + 1
        with sqlite3.connect(client.app.state.settings.db_path) as db:
            content = db.execute('SELECT content FROM attachment_uploads WHERE id=?',
                                 (response.json()['attachmentId'],)).fetchone()[0]
        expected = hashlib.sha256()
        for chunk in chunks:
            expected.update(chunk)
        assert len(content) == LIMIT and hashlib.sha256(content).digest() == expected.digest()
    else:
        assert response.status_code == 413, response.text
        assert response.json()['error']['code'] == 'file_too_large'
        assert validated == []  # Streaming guard rejects before format validation/staging.
        assert staged_snapshot(client) == before
        retry, retry_chunks = chunked_upload(client, actor, intent, 'boundary.txt', [b're', b'try'])
        assert retry.status_code == 200, retry.text
        assert retry_chunks == [(2, True), (3, False)]
        assert validated == [('boundary.txt', 5)]
        rows = staged_snapshot(client)
        assert len(rows) == len(before) + 1
        assert sum(row[2] == intent for row in rows) == 1


@pytest.mark.parametrize(('revocation', 'status', 'code'), [
    ('session', 401, 'unauthenticated'),
    ('email', 403, 'email_unverified'),
    ('posting', 403, 'posting_restricted'),
])
def test_authorization_revoked_during_validation_cannot_stage_or_consume_intent(
        client, monkeypatch, revocation, status, code):
    actor = login(client, 'lin.an@campus.example')
    existing = upload(client, actor, 'ht-preserved-draft-01', 'keep.txt', b'keep this draft')
    assert existing.status_code == 200, existing.text
    before = staged_snapshot(client)
    original = writes.validate_file
    calls = []
    token = actor['Authorization'].split(' ', 1)[1]
    db_path = client.app.state.settings.db_path

    def revoke_after_validation(name, raw):
        result = original(name, raw)
        # Reaching this hook establishes that the first authorization already passed.
        calls.append((name, raw))
        with sqlite3.connect(db_path) as db:
            subject = db.execute('SELECT forum_user_id FROM sessions WHERE token=?', (token,)).fetchone()[0]
            if revocation == 'session':
                assert db.execute('DELETE FROM sessions WHERE token=?', (token,)).rowcount == 1
            elif revocation == 'email':
                assert db.execute('UPDATE users SET email_verified=0 WHERE forum_user_id=?',
                                  (subject,)).rowcount == 1
            else:
                db.execute("""INSERT INTO decisions
                    (id,subject_user_id,actor_id,rule_code,reason,points_delta,action,version,
                     appeal_state,restriction_kind,restriction_enabled,created_at)
                    VALUES ('ht-posting-restriction',?,'ht-synthetic-staff','abuse',
                            'Synthetic validation-time restriction',0,'uphold',1,'none','posting',1,
                            '2026-01-01T00:00:00Z')""", (subject,))
        return result

    intent = 'ht-revoked-during-validation-01'
    with monkeypatch.context() as patch:
        patch.setattr(writes, 'validate_file', revoke_after_validation)
        denied = upload(client, actor, intent, 'proof.tex', b'HT synthetic proof')
    assert calls == [('proof.tex', b'HT synthetic proof')]
    assert denied.status_code == status, denied.text
    assert denied.json()['error']['code'] == code
    assert staged_snapshot(client) == before
    # A failed upload must leave the intent usable after eligibility is restored.
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE users SET email_verified=1 WHERE email='lin.an@campus.example'")
        db.execute("DELETE FROM decisions WHERE id='ht-posting-restriction'")
    if revocation == 'session':
        actor = login(client, 'lin.an@campus.example')
    retried = upload(client, actor, intent, 'proof.tex', b'HT synthetic proof')
    assert retried.status_code == 200, retried.text
    rows = staged_snapshot(client)
    assert len(rows) == len(before) + 1 and sum(row[2] == intent for row in rows) == 1
    assert all(row in rows for row in before)


def synthetic_pdf():
    """Construct a small one-page PDF; authorization tests do not claim rendering."""
    stream = b'BT /F1 12 Tf 20 100 Td (HT-SYNTHETIC-PDF-CONTENT) Tj ET\n'
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] '
               b'/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'endstream']
    data = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f'{number} 0 obj\n'.encode() + body + b'\nendobj\n')
    xref = len(data)
    data.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(data)


PDF = synthetic_pdf()
PDF_NAME = 'ht-sensitive-proof.pdf'


class Markup(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.links = []
        self.current_link = None
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.elements.append((tag, attrs))
        if tag == 'a':
            self.current_link = {'attrs': attrs, 'text': ''}
            self.links.append(self.current_link)

    def handle_endtag(self, tag):
        if tag == 'a':
            self.current_link = None

    def handle_data(self, data):
        if self.current_link is not None:
            self.current_link['text'] += data


def opened_pdf_content_path(client, shell_path, actor):
    shell = client.get(shell_path, headers=actor)
    assert shell.status_code == 200, shell.text
    assert PDF_NAME in shell.text and 'no-store' in shell.headers['cache-control']
    nodes = Markup(shell.text)
    paths = [attrs['data-pdf-url'] for _, attrs in nodes.elements if 'data-pdf-url' in attrs]
    assert len(paths) == 1 and paths[0].startswith('/')
    raw = client.get(paths[0], headers=actor)
    assert raw.status_code == 200 and raw.content == PDF
    assert 'no-store' in raw.headers['cache-control']
    return paths[0]


def assert_pdf_shell_and_old_content_denied(client, shell_path, content_path, actor, status):
    # Use the old address actually extracted before revocation, without refreshing the shell first.
    for path in (content_path, shell_path):
        response = client.get(path, headers=actor)
        assert response.status_code == status, response.text
        assert 'no-store' in response.headers['cache-control']
        assert PDF_NAME not in response.text
        assert b'HT-SYNTHETIC-PDF-CONTENT' not in response.content
        assert b'%PDF-' not in response.content
        assert 'content-disposition' not in response.headers


@pytest.mark.parametrize('revocation', ['reader-unlock', 'topic-private', 'community-private'])
def test_opened_public_pdf_shell_does_not_authorize_content_after_visibility_revocation(client, revocation):
    author = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'wei.wei@campus.example')
    staged = upload(client, author, 'ht-public-pdf-01', PDF_NAME, PDF)
    assert staged.status_code == 200, staged.text
    pdf = staged.json()['attachmentId']
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': 'HT public text [replyview]HT restricted PDF[/replyview]',
        'attachmentIds': [pdf], 'intentId': 'ht-public-pdf-post-01'})
    assert posted.status_code == 200, posted.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET email_verified=1 WHERE email='wei.wei@campus.example'")
    unlock = client.post('/api/v1/discussions/102/replies', headers=reader, json={
        'sourceMarkdown': 'HT synthetic reader unlock', 'intentId': 'ht-pdf-reader-unlock-01'})
    assert unlock.status_code == 200 and unlock.json()['state'] == 'published'
    shell_path = f'/pdf-preview/public/{pdf}'
    content_path = opened_pdf_content_path(client, shell_path, reader)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if revocation == 'reader-unlock':
            assert db.execute("UPDATE posts SET state='withdrawn' WHERE id=?",
                              (unlock.json()['postId'],)).rowcount == 1
        elif revocation == 'topic-private':
            assert db.execute("UPDATE topics SET visibility='private' WHERE id=102").rowcount == 1
        else:
            assert db.execute("UPDATE communities SET visibility='private' WHERE id="
                              '(SELECT community_id FROM topics WHERE id=102)').rowcount == 1
    assert_pdf_shell_and_old_content_denied(client, shell_path, content_path, reader, 404)


@pytest.mark.parametrize('kind', ['reply', 'topic'])
def test_opened_staff_pdf_shell_does_not_authorize_content_after_role_revocation(client, kind):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    staged = upload(client, author, 'ht-staff-pdf-01', PDF_NAME, PDF)
    assert staged.status_code == 200, staged.text
    pdf = staged.json()['attachmentId']
    if kind == 'reply':
        posted = client.post('/api/v1/discussions/105/replies', headers=author, json={
            'sourceMarkdown': 'HT pending reply', 'attachmentIds': [pdf], 'intentId': 'ht-pending-reply-01'})
        assert posted.status_code == 200 and posted.json()['state'] == 'pending', posted.text
        shell_path = f"/pdf-preview/staff-reply/105/{posted.json()['postNumber']}/{pdf}"
    else:
        posted = client.post('/api/v1/discussions', headers=author, json={
            'communityId': 'number-theory', 'title': 'HT pending PDF topic',
            'sourceMarkdown': 'HT pending proof', 'attachmentIds': [pdf], 'intentId': 'ht-pending-topic-01'})
        assert posted.status_code == 200 and posted.json()['state'] == 'pending', posted.text
        shell_path = f"/pdf-preview/staff-topic/{posted.json()['topicId']}/{pdf}"
    content_path = opened_pdf_content_path(client, shell_path, staff)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("UPDATE users SET roles='[]' WHERE email='s1@campus.example'").rowcount == 1
    assert_pdf_shell_and_old_content_denied(client, shell_path, content_path, staff, 403)


@pytest.mark.parametrize(('reference', 'official_path', 'player_key', 'player_value', 'part'), [
    ('BV1bU4y1c7it', '/video/BV1bU4y1c7it', 'bvid', 'BV1bU4y1c7it', 1),
    ('av675829674?p=3', '/video/av675829674', 'aid', '675829674', 3),
    ('https://www.bilibili.com/video/BV1bU4y1c7it?p=2',
     '/video/BV1bU4y1c7it', 'bvid', 'BV1bU4y1c7it', 2),
])
def test_bili_rendered_html_contains_separate_official_part_fallback_without_eager_iframe(
        reference, official_path, player_key, player_value, part):
    rendered = render_blocks(parse_blocks(f'[bili]{reference}[/bili]'))
    nodes = Markup(rendered)
    assert not any(tag == 'iframe' for tag, _ in nodes.elements)
    buttons = [attrs for tag, attrs in nodes.elements if tag == 'button' and 'data-bili-player' in attrs]
    assert len(buttons) == 1 and buttons[0]['type'] == 'button'
    player = urlsplit(buttons[0]['data-bili-player'])
    assert (player.scheme, player.netloc, player.path) == ('https', 'player.bilibili.com', '/player.html')
    query = parse_qs(player.query)
    assert query[player_key] == [player_value]
    assert query['page'] == [str(part)] and query['autoplay'] == ['0']
    fallback = [link for link in nodes.links if link['text'].strip() == '在 B 站打开']
    assert len(fallback) == 1
    official = urlsplit(fallback[0]['attrs']['href'])
    assert (official.scheme, official.netloc) == ('https', 'www.bilibili.com')
    assert official.path.rstrip('/') == official_path
    assert parse_qs(official.query)['p'] == [str(part)]
    # The fallback is a real anchor after the closed play button, usable without JS.
    assert rendered.index('</button>') < rendered.index('<a ')
