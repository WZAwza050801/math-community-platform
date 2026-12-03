import io
import json
import re
import random
import sqlite3
import struct
import zipfile
import zlib

import pytest
from fastapi.testclient import TestClient
from PIL import GifImagePlugin, Image, ImageChops, ImageCms, ImageStat, PngImagePlugin

from site_app import file_uploads
from site_app.errors import ApiError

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


_PRIVATE = b'synthetic-private-image-metadata'
_TAIL = b'synthetic-private-trailing-data'


def _png_chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def _png_parts(raw):
    offset = 8
    while offset < len(raw):
        size = struct.unpack_from('>I', raw, offset)[0]
        yield raw[offset + 4:offset + 8], raw[offset + 8:offset + 8 + size]
        offset += size + 12


def _webp_chunk(kind, data):
    return kind + struct.pack('<I', len(data)) + data + (b'\x00' if len(data) & 1 else b'')


def _webp_parts(raw):
    offset = 12
    end = struct.unpack_from('<I', raw, 4)[0] + 8
    while offset < end:
        size = struct.unpack_from('<I', raw, offset + 4)[0]
        yield raw[offset:offset + 4], raw[offset + 8:offset + 8 + size]
        offset += size + 8 + (size & 1)


def _riff(chunks):
    body = b'WEBP' + b''.join(_webp_chunk(kind, data) for kind, data in chunks)
    return b'RIFF' + struct.pack('<I', len(body)) + body


def _picture():
    image = Image.new('RGBA', (24, 16), (0, 0, 0, 0))
    image.paste((240, 20, 30, 255), (0, 0, 12, 8))
    image.paste((20, 230, 40, 128), (12, 0, 24, 8))
    image.paste((20, 30, 240, 255), (0, 8, 12, 16))
    return image


def _static_image(kind, orientation=1, palette=False):
    image = _picture()
    exif = Image.Exif()
    exif[274] = orientation
    exif[315] = _PRIVATE.decode()
    exif[34853] = {1: 'N', 2: (1, 2, 3)}
    options = {}
    if kind == 'JPEG':
        image = image.convert('RGB')
        options = {'quality': 98, 'subsampling': 0, 'comment': _PRIVATE}
    elif kind == 'PNG':
        info = PngImagePlugin.PngInfo()
        info.add_text('Comment', _PRIVATE.decode())
        info.add_text('CompressedComment', _PRIVATE.decode(), zip=True)
        info.add_itxt('XML:com.adobe.xmp', _PRIVATE.decode(), zip=True)
        info.add(b'vpAg', _PRIVATE)
        options['pnginfo'] = info
        if palette:
            image = image.quantize(colors=8)
    elif kind == 'WEBP':
        options = {'lossless': True, 'exact': True, 'xmp': _PRIVATE}
    out = io.BytesIO()
    image.save(out, format=kind, exif=exif, **options)
    return out.getvalue() + _TAIL


def _gif_animation(loop=3, local_frame=False):
    palette = bytes([0, 0, 0, 240, 20, 30, 20, 230, 40] + [0] * 759)
    first = Image.new('P', (8, 4), 0)
    first.putpalette(palette)
    first.putpixel((0, 0), 1)
    last = first.copy()
    last.putpixel((2, 0), 2)
    info = {'background': 0, 'transparency': 0, 'comment': _PRIVATE}
    if loop is not None:
        info['loop'] = loop
    header, _ = GifImagePlugin.getheader(first, info=info)
    raw = b''.join(header)
    raw += b'!\xff\x0bPRIVATEAPP1'  # arbitrary application metadata
    raw += bytes([len(_PRIVATE)]) + _PRIVATE + b'\x00'
    for frame, duration, disposal in ((first, 40, 1), (first, 70, 2), (last, 110, 3)):
        options = {'duration': duration, 'disposal': disposal, 'transparency': 0}
        if local_frame and frame is last:
            frame = last.crop((0, 0, 4, 2))
            changed_palette = bytearray(palette)
            changed_palette[6:9] = bytes([30, 80, 230])
            frame.putpalette(changed_palette)
            options['include_color_table'] = True
            raw += b''.join(GifImagePlugin.getdata(frame, offset=(2, 1), **options))
        else:
            raw += b''.join(GifImagePlugin.getdata(frame, **options))
    return raw + b';' + _TAIL


def _webp_animation(loop=3, orientation=1):
    first = _picture()
    last = first.copy()
    last.paste((40, 90, 120, 128), (5, 5, 10, 10))
    exif = Image.Exif()
    exif[274] = orientation
    exif[315] = _PRIVATE.decode()
    output = io.BytesIO()
    first.save(output, format='WEBP', save_all=True, append_images=[last], duration=[40, 110],
               loop=loop, lossless=True, exif=exif, xmp=_PRIVATE)
    chunks = list(_webp_parts(output.getvalue()))
    # Keep a separate duplicate frame; ordinary save_all can merge it.
    index = next(i for i, (kind, _) in enumerate(chunks) if kind == b'ANMF')
    control = bytearray(chunks[index][1])
    control[12:15] = (70).to_bytes(3, 'little')
    chunks.insert(index + 1, (b'ANMF', bytes(control)))
    chunks.insert(1, (b'priv', _PRIVATE))
    return _riff(chunks) + _TAIL


def _apng_animation(loop=3, orientation=1, default_image=False):
    first = _picture()
    last = first.copy()
    last.paste((40, 90, 120, 128), (5, 5, 10, 10))
    output = io.BytesIO()
    first.save(output, format='PNG')
    parts = list(_png_parts(output.getvalue()))
    chunks = [(b'IHDR', parts[0][1])]
    exif = Image.Exif()
    exif[274] = orientation
    exif[315] = _PRIVATE.decode()
    chunks += [(b'eXIf', exif.tobytes()[6:]), (b'tEXt', b'Comment\x00' + _PRIVATE),
               (b'vpAg', _PRIVATE), (b'acTL', struct.pack('>II', 3, loop))]
    if default_image:
        chunks.extend((kind, data) for kind, data in parts if kind == b'IDAT')
    sequence = 0
    for index, (frame, duration, disposal, blend) in enumerate(
            ((first, 40, 0, 0), (first, 70, 1, 1), (last, 110, 2, 0))):
        chunks.append((b'fcTL', struct.pack('>IIIIIHHBB', sequence, 24, 16, 0, 0,
                                          duration, 1000, disposal, blend)))
        sequence += 1
        output = io.BytesIO()
        frame.save(output, format='PNG')
        for kind, data in _png_parts(output.getvalue()):
            if kind != b'IDAT':
                continue
            if index == 0 and not default_image:
                chunks.append((b'IDAT', data))
            else:
                chunks.append((b'fdAT', struct.pack('>I', sequence) + data))
                sequence += 1
    chunks.append((b'IEND', b''))
    return b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in chunks) + _TAIL


def _decoded_frames(raw):
    with Image.open(io.BytesIO(raw)) as image:
        count = image.n_frames if hasattr(image, 'n_frames') else 1
        result = [image.info.get('loop'), image.info.get('default_image', False)]
        for index in range(count):
            image.seek(index)
            image.load()
            result.append((image.size, image.info.get('duration'), image.info.get('disposal'),
                           image.info.get('blend'), getattr(image, 'disposal_method', None),
                           image.convert('RGBA').tobytes()))
        return result


@pytest.mark.parametrize(('kind', 'suffix'), [('JPEG', '.jpg'), ('JPEG', '.jpeg'),
                                             ('PNG', '.png'), ('WEBP', '.webp')])
def test_image_metadata_and_tail_are_removed(kind, suffix):
    raw = _static_image(kind)
    name, media_type, clean = file_uploads.validate_file('private' + suffix, raw)
    assert name == 'private' + suffix and media_type.startswith('image/')
    assert _PRIVATE not in clean and _TAIL not in clean
    with Image.open(io.BytesIO(clean)) as image:
        image.load()
        assert not image.getexif()
        assert not any(key in image.info for key in ('exif', 'xmp', 'icc_profile', 'comment'))
    if kind != 'JPEG':
        assert _decoded_frames(raw) == _decoded_frames(clean)


@pytest.mark.parametrize('orientation', range(2, 9))
@pytest.mark.parametrize(('kind', 'suffix'), [('JPEG', '.jpg'), ('PNG', '.png'), ('WEBP', '.webp')])
def test_static_exif_orientation_is_baked_into_pixels(kind, suffix, orientation):
    raw = _static_image(kind, orientation)
    clean = file_uploads.validate_file('direction' + suffix, raw)[2]
    transforms = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
                  4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
                  6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE, 8: Image.Transpose.ROTATE_90}
    with Image.open(io.BytesIO(raw)) as source, Image.open(io.BytesIO(clean)) as result:
        source.load()
        result.load()
        expected = source.transpose(transforms[orientation]).convert('RGBA')
        assert result.size == expected.size
        assert not result.getexif()
        if kind == 'JPEG':
            assert max(ImageStat.Stat(ImageChops.difference(expected.convert('RGB'), result.convert('RGB'))).mean) < 5
        else:
            assert result.convert('RGBA').tobytes() == expected.tobytes()
    assert _PRIVATE not in clean and _TAIL not in clean


@pytest.mark.parametrize('orientation', [1, 6])
def test_palette_png_transparency_survives_cleaning(orientation):
    raw = _static_image('PNG', orientation, palette=True)
    clean = file_uploads.validate_file('palette.png', raw)[2]
    with Image.open(io.BytesIO(raw)) as source, Image.open(io.BytesIO(clean)) as result:
        expected = source.transpose(Image.Transpose.ROTATE_270) if orientation == 6 else source
        assert result.convert('RGBA').tobytes() == expected.convert('RGBA').tobytes()
        assert result.convert('RGBA').getchannel('A').getextrema()[0] == 0


@pytest.mark.parametrize('loop', [None, 0, 3])
@pytest.mark.parametrize('local_frame', [False, True])
def test_gif_preserves_duplicate_frames_delays_disposal_transparency_and_loop(loop, local_frame):
    raw = _gif_animation(loop, local_frame=local_frame)
    clean = file_uploads.validate_file('animation.gif', raw)[2]
    assert _PRIVATE not in clean and _TAIL not in clean and b'PRIVATEAPP1' not in clean
    assert _decoded_frames(raw) == _decoded_frames(clean)
    with Image.open(io.BytesIO(clean)) as image:
        assert image.n_frames == 3
        assert image.info.get('loop') == loop
        assert image.info['transparency'] == 0
    assert clean.endswith(b';')


@pytest.mark.parametrize('loop', [0, 3])
def test_webp_preserves_duplicate_frames_timing_loop_and_alpha(loop):
    raw = _webp_animation(loop)
    clean = file_uploads.validate_file('animation.webp', raw)[2]
    assert _PRIVATE not in clean and _TAIL not in clean
    assert _decoded_frames(raw) == _decoded_frames(clean)
    before = [(kind, data[:16] if kind == b'ANMF' else data) for kind, data in _webp_parts(raw)
              if kind in {b'ANIM', b'ANMF'}]
    after = [(kind, data[:16] if kind == b'ANMF' else data) for kind, data in _webp_parts(clean)
             if kind in {b'ANIM', b'ANMF'}]
    assert before == after  # controls and rectangles survive independent encoding
    assert set(k for k, _ in _webp_parts(clean)) <= {b'VP8X', b'ANIM', b'ANMF', b'ALPH', b'VP8 ', b'VP8L'}
    with Image.open(io.BytesIO(clean)) as image:
        assert image.n_frames == 3


@pytest.mark.parametrize('loop', [0, 3])
@pytest.mark.parametrize('default_image', [False, True])
def test_apng_keeps_default_image_frames_timing_loop_blend_and_disposal(loop, default_image):
    raw = _apng_animation(loop=loop, default_image=default_image)
    clean = file_uploads.validate_file('animation.png', raw)[2]
    assert _PRIVATE not in clean and _TAIL not in clean
    assert _decoded_frames(raw) == _decoded_frames(clean)
    keep = {b'IHDR', b'acTL', b'fcTL', b'fdAT', b'IDAT', b'IEND'}
    assert [(k, v) for k, v in _png_parts(raw) if k in keep] == list(_png_parts(clean))
    with Image.open(io.BytesIO(clean)) as image:
        assert image.n_frames == 3 + default_image


@pytest.mark.parametrize('orientation', range(2, 9))
@pytest.mark.parametrize(('suffix', 'factory'), [('.png', _apng_animation), ('.webp', _webp_animation)])
def test_oriented_animations_are_rejected_without_raw_fallback(suffix, factory, orientation):
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('oriented' + suffix, factory(orientation=orientation))
    assert error.value.status == 422 and error.value.code == 'invalid_image'


@pytest.mark.parametrize(('suffix', 'factory'), [('.png', _apng_animation), ('.webp', _webp_animation)])
def test_rejected_oriented_animation_does_not_enter_staging(client, suffix, factory):
    author = login(client, 'lin.an@campus.example')
    response = upload(client, author, 'oriented-no-staging-001', 'oriented' + suffix, factory(orientation=6))
    assert response.status_code == 422
    assert response.json()['error']['code'] == 'invalid_image'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM attachment_uploads WHERE intent_id='oriented-no-staging-001'").fetchone()[0] == 0


@pytest.mark.parametrize(('suffix', 'factory'), [('.jpg', lambda: _static_image('JPEG', 6)),
    ('.png', _apng_animation), ('.webp', _webp_animation), ('.gif', _gif_animation)])
def test_cleaned_image_staging_publish_retry_and_download(client, suffix, factory):
    author = login(client, 'lin.an@campus.example')
    other = login(client, 'qiao.bei@outside.example')
    raw = factory()
    response = upload(client, author, 'clean-image-stage-001', 'image' + suffix, raw)
    assert response.status_code == 200, response.text
    item = response.json()
    assert upload(client, author, 'clean-image-stage-001', 'image' + suffix, raw).json() == item
    assert upload(client, author, 'clean-image-stage-001', 'image' + suffix, raw + b'different').status_code == 409
    path = '/api/v1/me/file-drafts/' + item['attachmentId'] + '/content'
    assert client.get(path).status_code == 401
    assert client.get(path, headers=other).status_code == 404
    staged = client.get(path, headers=author)
    assert staged.status_code == 200
    assert _PRIVATE not in staged.content and _TAIL not in staged.content
    assert staged.headers['cache-control'] == 'private, no-store'
    assert staged.headers['x-content-type-options'] == 'nosniff'
    assert client.get('/api/v1/attachments/' + item['attachmentId'] + '/content').status_code == 404
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '合成图片元数据清理', 'intentId': 'clean-image-publish-001',
        'attachmentIds': [item['attachmentId']]})
    assert posted.status_code == 200, posted.text
    assert client.get(path, headers=author).status_code == 404
    downloaded = client.get('/api/v1/attachments/' + item['attachmentId'] + '/content')
    assert downloaded.status_code == 200 and downloaded.content == staged.content


@pytest.mark.parametrize(('suffix', 'factory'), [('.png', _apng_animation),
    ('.webp', _webp_animation), ('.gif', _gif_animation), ('.jpg', lambda: _static_image('JPEG'))])
def test_truncated_images_are_rejected(suffix, factory):
    raw = factory().split(_TAIL)[0]
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('broken' + suffix, raw[:len(raw) // 2])
    assert error.value.status == 422


def test_png_requires_valid_crc_and_terminator():
    raw = _apng_animation().split(_TAIL)[0]
    for broken in (raw[:-12], raw[:-1] + bytes([raw[-1] ^ 1])):
        with pytest.raises(ApiError) as error:
            file_uploads.validate_file('broken.png', broken)
        assert error.value.code == 'invalid_image'


def test_invalid_webp_chunk_length_is_rejected():
    raw = bytearray(_webp_animation())
    struct.pack_into('<I', raw, 16, len(raw) * 2)
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('broken.webp', bytes(raw))
    assert error.value.code == 'invalid_image'


def test_semantic_change_after_container_cleaning_is_rejected(monkeypatch):
    raw = _apng_animation()
    monkeypatch.setattr(file_uploads, '_strip_png', lambda data: png())
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('lost-animation.png', raw)
    assert error.value.code == 'invalid_image'


def test_reencoded_output_is_bounded_during_writes(monkeypatch):
    raw = _static_image('JPEG', 6)
    def excessive_output(self, fp, *args, **kwargs):
        fp.write(b'x' * (file_uploads.MAX_FILE_BYTES + 1))
    monkeypatch.setattr(Image.Image, 'save', excessive_output)
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('large.jpg', raw)
    assert error.value.status == 413 and error.value.code == 'file_too_large'


def test_image_dimension_frame_and_pixel_limits_are_unchanged():
    raw = _gif_animation().split(_TAIL)[0]
    cases = []
    for width, height in ((8193, 1), (8192, 8192)):
        header = bytearray(raw)
        struct.pack_into('<HH', header, 6, width, height)
        cases.append(bytes(header))
    first = Image.new('P', (1, 1))
    header, _ = GifImagePlugin.getheader(first)
    cases.append(b''.join(header) + b''.join(GifImagePlugin.getdata(first)) * 201 + b';')
    for data in cases:
        with pytest.raises(ApiError) as error:
            file_uploads.validate_file('too-large.gif', data)
        assert error.value.code == 'invalid_image'


@pytest.mark.parametrize('orientation', [1, 6])
@pytest.mark.parametrize('color_type', [0, 2, 6])
def test_16_bit_png_preserves_precision_or_rejects_unsupported_transform(orientation, color_type):
    channels = {0: 1, 2: 3, 6: 4}[color_type]
    row = b'\x00' + b''.join(struct.pack('>H', value) for value in
                            [257, 258, 12345, 65535][:channels] * 2)
    exif = Image.Exif()
    exif[274] = orientation
    chunks = [(b'IHDR', struct.pack('>IIBBBBB', 2, 1, 16, color_type, 0, 0, 0)),
              (b'eXIf', exif.tobytes()[6:]), (b'IDAT', zlib.compress(row)), (b'IEND', b'')]
    raw = b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in chunks)
    if orientation != 1 and color_type != 0:
        with pytest.raises(ApiError) as error:
            file_uploads.validate_file('precision.png', raw)
        assert error.value.code == 'invalid_image'
    else:
        clean = file_uploads.validate_file('precision.png', raw)[2]
        assert clean[24] == 16
        if orientation == 1:
            assert [(k, v) for k, v in chunks if k != b'eXIf'] == list(_png_parts(clean))
        else:
            with Image.open(io.BytesIO(raw)) as source, Image.open(io.BytesIO(clean)) as result:
                assert source.transpose(Image.Transpose.ROTATE_270).tobytes() == result.tobytes()


@pytest.mark.parametrize('orientation', [0, 9, 'bad'])
def test_malformed_exif_orientation_fails_closed(orientation):
    if isinstance(orientation, str):
        exif = (b'Exif\x00\x00MM\x00*' + struct.pack('>IH', 8, 1) +
                struct.pack('>HHI4sI', 274, 2, 4, b'bad\x00', 0))
    else:
        exif = Image.Exif()
        exif[274] = orientation
    output = io.BytesIO()
    _picture().save(output, format='PNG', exif=exif)
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('bad-direction.png', output.getvalue())
    assert error.value.code == 'invalid_image'


def test_jpeg_semantic_change_during_encoding_is_rejected(monkeypatch):
    raw = _static_image('JPEG', 6)
    wrong = io.BytesIO()
    Image.new('RGB', (16, 24), 'black').save(wrong, format='JPEG')
    monkeypatch.setattr(Image.Image, 'save', lambda self, fp, *args, **kwargs: fp.write(wrong.getvalue()))
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('changed.jpg', raw)
    assert error.value.code == 'invalid_image'


def test_png_unknown_critical_chunk_is_rejected():
    raw = png()
    raw = raw[:33] + _png_chunk(b'ABCD', _PRIVATE) + raw[33:]
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('unknown.png', raw)
    assert error.value.code == 'invalid_image'


def test_gif_plain_text_rendering_is_rejected():
    raw = _gif_animation().split(_TAIL)[0]
    text = b'!\x01\x0c' + struct.pack('<HHHHBBBB', 0, 0, 8, 4, 1, 1, 1, 0) + b'\x04text\x00'
    raw = raw[:-1] + text + b';'
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('rendered-text.gif', raw)
    assert error.value.code == 'invalid_image'


def test_webp_nested_metadata_and_padding_are_removed():
    raw = _webp_animation()
    chunks = []
    for kind, data in _webp_parts(raw):
        if kind == b'ANMF':
            data += _webp_chunk(b'priv', _PRIVATE + b'x')
        chunks.append((kind, data))
    raw = _riff(chunks) + _TAIL
    clean = file_uploads.validate_file('nested.webp', raw)[2]
    assert _PRIVATE not in clean and _TAIL not in clean
    assert _decoded_frames(raw) == _decoded_frames(clean)
    for kind, data in _webp_parts(clean):
        if kind == b'ANMF':
            offset = 16
            while offset < len(data):
                length = struct.unpack_from('<I', data, offset + 4)[0]
                assert data[offset:offset + 4] in {b'ALPH', b'VP8 ', b'VP8L'}
                if length & 1:
                    assert data[offset + 8 + length] == 0
                offset += 8 + length + (length & 1)


@pytest.mark.parametrize('flags', [0, 1, 2, 3])
def test_webp_blend_disposal_flags_are_preserved(flags):
    chunks = []
    for kind, data in _webp_parts(_webp_animation()):
        if kind == b'ANMF':
            data = data[:15] + bytes([flags]) + data[16:]
        chunks.append((kind, data))
    raw = _riff(chunks)
    clean = file_uploads.validate_file('playback.webp', raw)[2]
    assert _decoded_frames(raw) == _decoded_frames(clean)
    assert [v[:16] for k, v in _webp_parts(raw) if k == b'ANMF'] == [
        v[:16] for k, v in _webp_parts(clean) if k == b'ANMF']


@pytest.mark.parametrize('orientation', [1, 6])
@pytest.mark.parametrize('mode', ['RGB', 'L'])
def test_png_transparent_color_key_survives_direction_transform(mode, orientation):
    image = _picture().convert(mode)
    transparency = image.getpixel((0, 0))
    exif = Image.Exif()
    exif[274] = orientation
    output = io.BytesIO()
    image.save(output, format='PNG', transparency=transparency, exif=exif)
    raw = output.getvalue()
    clean = file_uploads.validate_file('transparent-key.png', raw)[2]
    with Image.open(io.BytesIO(raw)) as source, Image.open(io.BytesIO(clean)) as result:
        expected = source.transpose(Image.Transpose.ROTATE_270) if orientation == 6 else source
        assert result.convert('RGBA').tobytes() == expected.convert('RGBA').tobytes()
        assert result.convert('RGBA').getchannel('A').getextrema() == (0, 255)


def _assert_invalid_image(raw, suffix):
    with pytest.raises(ApiError) as error:
        file_uploads.validate_file('rejected' + suffix, raw)
    assert (error.value.status, error.value.code) == (422, 'invalid_image')


def _linear_profile():
    profile = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes())
    for index in range(struct.unpack_from('>I', profile, 128)[0]):
        tag, offset, size = struct.unpack_from('>4sII', profile, 132 + index * 12)
        if tag in {b'rTRC', b'gTRC', b'bTRC'}:
            profile[offset:offset + size] = (b'para' + b'\x00' * 4 + struct.pack('>HHI', 0, 0, 65536) +
                                             b'\x00' * (size - 16))
    return bytes(profile)


def _profile_image(kind, profile, mode='RGB', orientation=1):
    image = Image.new(mode, (8, 4), (128, 128, 128, 91) if mode == 'RGBA' else 128 if mode == 'L' else (128, 128, 128))
    exif = Image.Exif()
    exif[274] = orientation
    output = io.BytesIO()
    options = {'lossless': True, 'exact': True} if kind == 'WEBP' else {}
    image.save(output, format=kind, icc_profile=profile, exif=exif, **options)
    return output.getvalue()


@pytest.mark.parametrize('orientation', [1, 6])
@pytest.mark.parametrize(('kind', 'suffix', 'mode'), [('PNG', '.png', 'RGB'), ('PNG', '.png', 'RGBA'),
    ('JPEG', '.jpg', 'RGB'), ('WEBP', '.webp', 'RGB'), ('WEBP', '.webp', 'RGBA')])
def test_linear_icc_is_converted_to_srgb_before_removal(kind, suffix, mode, orientation):
    raw = _profile_image(kind, _linear_profile(), mode, orientation)
    clean = file_uploads.validate_file('linear' + suffix, raw)[2]
    with Image.open(io.BytesIO(clean)) as result:
        result.load()
        assert result.size == ((4, 8) if orientation == 6 else (8, 4))
        assert result.convert('RGB').getpixel((0, 0)) == (188, 188, 188)
        assert 'icc_profile' not in result.info and not result.getexif()
        if mode == 'RGBA':
            assert result.getchannel('A').getextrema() == (91, 91)
        if kind == 'PNG':
            assert result.info['srgb'] == 0


@pytest.mark.parametrize(('kind', 'suffix'), [('PNG', '.png'), ('JPEG', '.jpg'), ('WEBP', '.webp')])
@pytest.mark.parametrize('profile', [_PRIVATE, b'', b'\x00' * 132])
def test_invalid_icc_is_rejected_instead_of_removed(kind, suffix, profile):
    raw = _profile_image(kind, _PRIVATE if not profile else profile)
    if not profile:
        if kind == 'PNG':
            raw = b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, b'ICC\x00\x00' + zlib.compress(b'') if k == b'iCCP' else v)
                                                 for k, v in _png_parts(raw))
        elif kind == 'WEBP':
            raw = _riff([(k, b'' if k == b'ICCP' else v) for k, v in _webp_parts(raw)])
        else:
            raw = raw.replace(b'ICC_PROFILE\x00\x01\x01', b'ICC_PROFILE\x00\x02\x02', 1)
    _assert_invalid_image(raw, suffix)


@pytest.mark.parametrize('case', ['gray', 'palette', '16bit', 'apng', 'webp_animation', 'gif'])
def test_unsupported_profile_pixel_formats_and_animations_are_rejected(case):
    profile = _linear_profile()
    if case == 'gray':
        raw, suffix = _profile_image('PNG', profile, 'L'), '.png'
    elif case in {'palette', '16bit'}:
        image = Image.new('P' if case == 'palette' else 'I;16', (2, 2))
        output = io.BytesIO()
        image.save(output, format='PNG', icc_profile=profile)
        raw, suffix = output.getvalue(), '.png'
    elif case == 'apng':
        raw = _apng_animation()
        raw = raw[:33] + _png_chunk(b'iCCP', b'ICC\x00\x00' + zlib.compress(profile)) + raw[33:]
        suffix = '.png'
    elif case == 'webp_animation':
        chunks = [(k, bytes([v[0] | 0x20]) + v[1:] if k == b'VP8X' else v)
                  for k, v in _webp_parts(_webp_animation())]
        chunks.insert(1, (b'ICCP', profile))
        raw, suffix = _riff(chunks), '.webp'
    else:
        raw = _gif_animation().split(_TAIL)[0]
        raw = raw[:-1] + b'!\xff\x0bICCRGBG1012\x03icc\x00;'
        suffix = '.gif'
    _assert_invalid_image(raw, suffix)


@pytest.mark.parametrize('declarations', [
    [(b'gAMA', struct.pack('>I', 100000))], [(b'cHRM', b'\x00' * 32)],
    [(b'sRGB', b'\x00'), (b'gAMA', struct.pack('>I', 100000))],
    [(b'sRGB', b'\x04')], [(b'sRGB', b'\x00'), (b'sRGB', b'\x00')],
    [(b'cICP', b'\x01\x0d\x00\x01')], [(b'mDCV', b'\x00' * 24)], [(b'cLLI', b'\x00' * 8)],
    [(b'iCCP', b'bad')], [(b'iCCP', b'ICC\x00\x00' + zlib.compress(_linear_profile()) + _PRIVATE)],
    [(b'iCCP', b'ICC\x00\x00' + zlib.compress(_linear_profile())), (b'sRGB', b'\x00')]])
def test_unsupported_or_conflicting_png_color_declarations_are_rejected(declarations):
    raw = png()
    raw = raw[:33] + b''.join(_png_chunk(k, v) for k, v in declarations) + raw[33:]
    _assert_invalid_image(raw, '.png')


def test_standard_srgb_png_declarations_keep_display_convention():
    declarations = [(b'sRGB', b'\x01'), (b'gAMA', struct.pack('>I', 45455)),
                    (b'cHRM', struct.pack('>8I', 31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000))]
    raw = png()
    raw = raw[:33] + b''.join(_png_chunk(k, v) for k, v in declarations) + raw[33:]
    clean = file_uploads.validate_file('srgb.png', raw)[2]
    assert _decoded_frames(raw) == _decoded_frames(clean)
    assert (b'sRGB', b'\x01') in list(_png_parts(clean))


@pytest.mark.parametrize('animation', [False, True])
@pytest.mark.parametrize('tail', [_PRIVATE, zlib.compress(b'second stream'), b'\x00'])
@pytest.mark.parametrize('orientation', [1, 6])
def test_png_compressed_stream_tail_is_rejected(animation, tail, orientation):
    raw = _apng_animation() if animation else _static_image('PNG', orientation)
    target = b'fdAT' if animation else b'IDAT'
    changed = False
    chunks = []
    for kind, data in _png_parts(raw):
        if kind == target and not changed:
            data += tail
            changed = True
        chunks.append(_png_chunk(kind, data))
    _assert_invalid_image(b'\x89PNG\r\n\x1a\n' + b''.join(chunks), '.png')


@pytest.mark.parametrize('extra', [-1, 1, 1000000])
def test_png_expansion_must_equal_scanline_layout(extra):
    raw = png()
    chunks = []
    for kind, data in _png_parts(raw):
        if kind == b'IDAT':
            decoded = zlib.decompress(data)
            decoded = decoded[:extra] if extra < 0 else decoded + b'\x00' * extra
            data = zlib.compress(decoded)
        chunks.append(_png_chunk(kind, data))
    _assert_invalid_image(b'\x89PNG\r\n\x1a\n' + b''.join(chunks), '.png')


def test_png_adam7_scanline_budget_and_split_stream():
    # Seven Adam7 passes for an 8x8 RGB image, all black, filter zero.
    lengths = [(1, 1), (1, 1), (2, 1), (2, 2), (4, 2), (4, 4), (8, 4)]
    data = zlib.compress(b''.join(b'\x00' * (rows * (1 + width * 3)) for width, rows in lengths))
    chunks = [(b'IHDR', struct.pack('>IIBBBBB', 8, 8, 8, 2, 0, 0, 1))]
    chunks += [(b'IDAT', data[:3]), (b'IDAT', data[3:]), (b'IEND', b'')]
    raw = b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in chunks)
    assert file_uploads.validate_file('adam7.png', raw)[2] == raw
    chunks[2] = (b'IDAT', data[3:] + _PRIVATE)
    _assert_invalid_image(b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in chunks), '.png')


def _small_gif(payload):
    # min-code-size 2: CLEAR=4, pixel=0, EOI=5, packed low bits first.
    return (b'GIF89a' + struct.pack('<HHBBB', 1, 1, 0x80, 0, 0) + b'\x00' * 3 + b'\xff' * 3 +
            b',' + struct.pack('<HHHHB', 0, 0, 1, 1, 0) + b'\x02' + payload + b';')


@pytest.mark.parametrize('payload', [b'\x03\x44\x01X\x00', b'\x02\x44\x01\x03abc\x00',
                                    b'\x01\x04\x00', b'\x02\x7c\x01\x00'])
def test_gif_post_eoi_bytes_missing_eoi_and_illegal_codes_are_rejected(payload):
    _assert_invalid_image(_small_gif(payload), '.gif')


def test_gif_unused_high_bits_are_zeroed():
    raw = _small_gif(b'\x02\x44\xff\x00')
    clean = file_uploads.validate_file('padding.gif', raw)[2]
    assert clean == _small_gif(b'\x02\x44\x01\x00')
    assert _decoded_frames(raw) == _decoded_frames(clean)


def test_gif_lzw_dictionary_growth_is_accepted():
    image = Image.frombytes('P', (256, 256), random.Random(20261202).randbytes(65536))
    image.putpalette(bytes(range(256)) * 3)
    output = io.BytesIO()
    image.save(output, format='GIF')
    raw = output.getvalue()
    assert _decoded_frames(raw) == _decoded_frames(file_uploads.validate_file('dictionary.gif', raw)[2])


@pytest.mark.parametrize('lossless', [False, True])
@pytest.mark.parametrize('animation', [False, True])
def test_webp_bitstream_private_tails_are_canonically_removed(lossless, animation):
    image = _picture()
    output = io.BytesIO()
    if animation:
        changed = image.copy()
        changed.paste((10, 90, 180, 91), (4, 2, 12, 10))
        image.save(output, format='WEBP', save_all=True, append_images=[changed], duration=[40, 70],
                   loop=2, lossless=lossless, exact=True)
    else:
        image.save(output, format='WEBP', lossless=lossless, exact=True)
    original = output.getvalue()
    def infected(chunks):
        result = []
        for kind, data in chunks:
            if kind in {b'VP8 ', b'VP8L'}:
                data += _PRIVATE
            elif kind == b'ANMF':
                local = b'RIFF' + struct.pack('<I', len(data) - 12) + b'WEBP' + data[16:]
                data = data[:16] + b''.join(_webp_chunk(k, v) for k, v in infected(_webp_parts(local)))
            result.append((kind, data))
        return result
    raw = _riff(infected(_webp_parts(original)))
    clean = file_uploads.validate_file('tail.webp', raw)[2]
    assert _PRIVATE not in clean
    assert _decoded_frames(original) == _decoded_frames(clean)
    if animation:
        assert [v[:16] for k, v in _webp_parts(raw) if k == b'ANMF'] == [
            v[:16] for k, v in _webp_parts(clean) if k == b'ANMF']


@pytest.mark.parametrize('suffix', ['.png', '.gif'])
def test_compressed_tail_rejection_does_not_enter_staging(client, suffix):
    if suffix == '.gif':
        raw = _small_gif(b'\x02\x44\x01\x03abc\x00')
    else:
        raw = b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v + _PRIVATE if k == b'IDAT' else v)
                                               for k, v in _png_parts(png()))
    author = login(client, 'lin.an@campus.example')
    response = upload(client, author, 'stream-no-staging-001', 'rejected' + suffix, raw)
    assert response.status_code == 422 and response.json()['error']['code'] == 'invalid_image'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM attachment_uploads WHERE intent_id='stream-no-staging-001'").fetchone()[0] == 0


@pytest.mark.parametrize('case', ['missing_eof', 'extra_idat', 'extra_fdat', 'small_frame'])
def test_png_apng_stream_boundaries_are_checked_before_decoding(case):
    raw = _apng_animation() if case in {'extra_fdat', 'small_frame'} else png()
    chunks = []
    changed = False
    for kind, data in _png_parts(raw):
        if case == 'missing_eof' and kind == b'IDAT':
            data = data[:-1]
        if case == 'small_frame' and kind == b'fcTL' and not changed:
            # Second animation frame may be local; its original scanlines are too large.
            if struct.unpack_from('>I', data)[0] > 0:
                data = data[:4] + struct.pack('>II', 12, 8) + data[12:]
                changed = True
        chunks.append((kind, data))
        if case == 'extra_idat' and kind == b'IDAT':
            chunks.append((kind, _PRIVATE))
        if case == 'extra_fdat' and kind == b'fdAT' and not changed:
            chunks[-1] = (kind, data + _PRIVATE)
            changed = True
    _assert_invalid_image(b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in chunks), '.png')


def test_png_stream_decompression_uses_bounded_output(monkeypatch):
    output = io.BytesIO()
    Image.new('RGBA', (700, 400)).save(output, format='PNG')
    factory = zlib.decompressobj
    limits = []
    class RecordingDecoder:
        def __init__(self):
            self.decoder = factory()
        def decompress(self, data, max_length):
            limits.append(max_length)
            assert 0 < max_length <= 65536
            result = self.decoder.decompress(data, max_length)
            assert len(result) <= max_length
            return result
        def __getattr__(self, name):
            return getattr(self.decoder, name)
    monkeypatch.setattr(zlib, 'decompressobj', RecordingDecoder)
    file_uploads._validate_png_streams(output.getvalue())
    assert len(limits) > 10


def test_gif_eoi_can_cross_subblocks_and_clear_scanning_is_bounded():
    raw = _small_gif(b'\x01\x44\x01\x01\x00')
    assert _decoded_frames(raw) == _decoded_frames(file_uploads.validate_file('split.gif', raw)[2])
    # Repeated CLEAR codes expand nothing; a pixel budget alone would not stop them.
    codes = [4] * 4100 + [0, 5]
    packed = sum(code << (3 * index) for index, code in enumerate(codes)).to_bytes((len(codes) * 3 + 7) // 8, 'little')
    payload = b''.join(bytes([len(packed[i:i + 255])]) + packed[i:i + 255] for i in range(0, len(packed), 255)) + b'\x00'
    _assert_invalid_image(_small_gif(payload), '.gif')


@pytest.mark.parametrize('lossless', [False, True])
def test_webp_local_rectangles_alpha_background_and_duplicate_controls_survive(lossless):
    local = Image.new('RGBA', (4, 2), (40, 100, 180, 91))
    local.putpixel((0, 0), (10, 20, 30, 0))
    output = io.BytesIO()
    local.save(output, format='WEBP', lossless=lossless, exact=True)
    payload = b''.join(_webp_chunk(k, v + _PRIVATE if k in {b'VP8 ', b'VP8L'} else v)
                       for k, v in _webp_parts(output.getvalue()) if k in {b'ALPH', b'VP8 ', b'VP8L'})
    control = (1).to_bytes(3, 'little') + (2).to_bytes(3, 'little') + (3).to_bytes(3, 'little') + (1).to_bytes(3, 'little')
    chunks = [(b'VP8X', b'\x12\x00\x00\x00' + (23).to_bytes(3, 'little') + (15).to_bytes(3, 'little')),
              (b'ANIM', b'\x10\x20\x30\x80\x03\x00')]
    for duration, flags in ((40, 0), (70, 3), (110, 1)):
        chunks.append((b'ANMF', control + duration.to_bytes(3, 'little') + bytes([flags]) + payload))
    raw = _riff(chunks)
    clean = file_uploads.validate_file('rectangles.webp', raw)[2]
    assert _PRIVATE not in clean and _decoded_frames(raw) == _decoded_frames(clean)
    assert [(k, v[:16]) for k, v in chunks if k in {b'ANIM', b'ANMF'}] == [
        (k, v[:16]) for k, v in _webp_parts(clean) if k in {b'ANIM', b'ANMF'}]


@pytest.mark.parametrize('case', ['late_png', 'huge_png', 'jpeg_segments', 'webp_flag', 'icc_tag_bounds', 'cmyk'])
def test_incomplete_or_unusable_color_profiles_fail_closed(case):
    profile = _linear_profile()
    if case == 'late_png':
        parts = list(_png_parts(png()))
        parts.insert(-1, (b'iCCP', b'ICC\x00\x00' + zlib.compress(profile)))
        raw, suffix = b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in parts), '.png'
    elif case == 'huge_png':
        raw = png()
        raw = raw[:33] + _png_chunk(b'iCCP', b'ICC\x00\x00' + zlib.compress(b'x' * (1024 * 1024 + 1))) + raw[33:]
        suffix = '.png'
    elif case == 'jpeg_segments':
        raw = _profile_image('JPEG', profile)
        raw = raw.replace(b'ICC_PROFILE\x00\x01\x01', b'ICC_PROFILE\x00\x01\x02', 1)
        suffix = '.jpg'
    elif case == 'webp_flag':
        raw = _riff([(k, bytes([v[0] & ~0x20]) + v[1:] if k == b'VP8X' else v)
                     for k, v in _webp_parts(_profile_image('WEBP', profile))])
        suffix = '.webp'
    elif case == 'icc_tag_bounds':
        damaged = bytearray(profile)
        struct.pack_into('>I', damaged, 136, len(profile) + 1)
        raw, suffix = _profile_image('PNG', bytes(damaged)), '.png'
    else:
        output = io.BytesIO()
        Image.new('CMYK', (4, 2)).save(output, format='JPEG', icc_profile=profile)
        raw, suffix = output.getvalue(), '.jpg'
    _assert_invalid_image(raw, suffix)


def test_icc_transparent_color_key_is_preserved_as_alpha():
    image = Image.new('RGB', (2, 1), (128, 128, 128))
    image.putpixel((1, 0), (64, 64, 64))
    output = io.BytesIO()
    image.save(output, format='PNG', icc_profile=_linear_profile(), transparency=(128, 128, 128))
    clean = file_uploads.validate_file('color-key.png', output.getvalue())[2]
    with Image.open(io.BytesIO(clean)) as result:
        assert result.convert('RGBA').getpixel((0, 0)) == (188, 188, 188, 0)
        assert result.convert('RGBA').getpixel((1, 0)) == (137, 137, 137, 255)


@pytest.mark.parametrize('suffix', ['.png', '.jpg', '.webp'])
def test_invalid_icc_does_not_enter_staging(client, suffix):
    kind = {'.png': 'PNG', '.jpg': 'JPEG', '.webp': 'WEBP'}[suffix]
    author = login(client, 'lin.an@campus.example')
    response = upload(client, author, 'icc-no-staging-001', 'rejected' + suffix, _profile_image(kind, _PRIVATE))
    assert response.status_code == 422 and response.json()['error']['code'] == 'invalid_image'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM attachment_uploads WHERE intent_id='icc-no-staging-001'").fetchone()[0] == 0


@pytest.mark.parametrize('case', ['too_many_frames', 'fdat_without_control'])
def test_apng_rejects_extra_controls_or_mixed_stream_types(case):
    chunks = []
    for kind, data in _png_parts(_apng_animation()):
        if case == 'too_many_frames' and kind == b'acTL':
            data = struct.pack('>II', 1, 3)
        chunks.append((kind, data))
        if case == 'fdat_without_control' and kind == b'IDAT':
            chunks.append((b'fdAT', struct.pack('>I', 1)))
    raw = b'\x89PNG\r\n\x1a\n' + b''.join(_png_chunk(k, v) for k, v in chunks)
    _assert_invalid_image(raw, '.png')


@pytest.mark.parametrize('animation', [False, True])
def test_webp_semantic_change_during_canonical_encoding_is_rejected(monkeypatch, animation):
    raw = _webp_animation() if animation else _static_image('WEBP')
    original_save = Image.Image.save
    def changed_save(self, fp, *args, **kwargs):
        original_save(Image.new('RGBA', self.size, (255, 255, 255, 255)), fp, *args, **kwargs)
    monkeypatch.setattr(Image.Image, 'save', changed_save)
    _assert_invalid_image(raw, '.webp')
