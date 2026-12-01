import sqlite3
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'reply-visible.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'reply-visible-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def setup_secret(client):
    source = '公开开头 [replyview]secret-l178-token[/replyview] 公开结尾'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND author_id='user-b'")
        db.execute("UPDATE posts SET author_id='user-a',source_markdown=? WHERE topic_id=102 AND post_number=3", (source,))
        attachment = db.execute("SELECT id FROM attachments WHERE topic_id=102 AND post_number=3 LIMIT 1").fetchone()[0]
        number = db.execute('SELECT MAX(post_number)+1 FROM posts WHERE topic_id=102').fetchone()[0]
        db.execute('''INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version)
                      VALUES (102,?,'user-b','等待审核的回复','pending','2026-11-28',1)''', (number,))
        db.commit()
    return source, attachment, number


def find_post(client, headers=None, number=3):
    response = client.get('/api/v1/discussions/102', headers=headers or {})
    assert response.status_code == 200 and 'no-store' in response.headers['cache-control']
    return next(post for post in response.json()['posts'] if post['postNumber'] == number)


def test_media_in_restricted_source_is_not_sent_to_locked_readers(client):
    setup_secret(client)
    secret = 'https://example.org/secret-media-l178.mp4'
    source = f'公开 [replyview][video]{secret}[/video] ![私图](https://example.org/hidden-l178.png)[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    reader = login(client, 'qiao.bei@outside.example')
    author = login(client, 'lin.an@campus.example')
    for headers in ({}, reader):
        assert 'secret-media-l178' not in str(find_post(client, headers))
        assert 'hidden-l178' not in client.get('/discussions/102', headers=headers).text
    assert 'secret-media-l178' in str(find_post(client, author))


def test_windows_tilde_fence_in_restricted_source_stays_private_and_matches_preview(client):
    setup_secret(client)
    source = '公开 [replyview]\r\n\r\n~~~tex\r\n$$FENCE-SECRET$$\r\n~~~\r\n\r\n[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200
    author = login(client, 'lin.an@campus.example')
    own = find_post(client, author)
    assert own['sourceMarkdown'] == source and own['blocks'] == preview.json()['blocks']
    assert any(block['type'] == 'code' and 'FENCE-SECRET' in block['text'] for block in own['blocks'])
    assert 'FENCE-SECRET' not in str(find_post(client))
    assert 'FENCE-SECRET' not in client.get('/discussions/102').text


def test_indented_code_respects_reply_visibility_in_preview_source_and_quote(client):
    _, _, pending_number = setup_secret(client)
    source = ('公开\n\n    print("$$PUBLIC-CODE$$")\n\n[replyview]\n\n'
              '    print("$$INDENT-SECRET$$")\n    \\(x\\)\n\n[/replyview]')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    author = login(client, 'lin.an@campus.example')
    reader = login(client, 'qiao.bei@outside.example')
    own = find_post(client, author)
    assert own['sourceMarkdown'] == source and own['blocks'] == preview.json()['blocks']
    assert [block['type'] for block in own['blocks']].count('code') == 2
    for viewer in ({}, reader):
        post = find_post(client, viewer)
        assert 'INDENT-SECRET' not in str(post)
        assert any(block['type'] == 'code' and '$$PUBLIC-CODE$$' in block['text'] for block in post['blocks'])
    assert 'INDENT-SECRET' not in client.get('/discussions/102').text
    assert 'INDENT-SECRET' not in client.get('/discussions/102/reply?postNumber=3', headers=reader).text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=?", (pending_number,))
    assert 'INDENT-SECRET' in str(find_post(client, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (pending_number,))
    assert 'INDENT-SECRET' not in str(find_post(client, reader))


def test_restricted_table_stays_private_in_source_html_and_quote(client):
    _, _, pending_number = setup_secret(client)
    source = '公开 [replyview]\n\n| 项目 | 结果 |\n|---|---|\n| 秘密 | TABLE-SECRET |\n\n[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    owned = find_post(client, author)
    assert owned['sourceMarkdown'] == source and owned['blocks'] == preview.json()['blocks']
    assert 'TABLE-SECRET' in str(find_post(client, staff))
    assert '<table' in preview.json()['html'] and 'TABLE-SECRET' in preview.json()['html']
    assert 'TABLE-SECRET' not in str(find_post(client))
    assert 'TABLE-SECRET' not in client.get('/discussions/102').text
    reader = login(client, 'qiao.bei@outside.example')
    quote = client.get('/discussions/102/reply?postNumber=3', headers=reader)
    assert 'TABLE-SECRET' not in quote.text
    assert 'TABLE-SECRET' not in str(find_post(client, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=?", (pending_number,))
        db.commit()
    assert 'TABLE-SECRET' in str(find_post(client, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (pending_number,))
        db.commit()
    assert 'TABLE-SECRET' not in str(find_post(client, reader))


def test_malformed_table_keeps_public_extra_cell_and_redacts_private_cell(client):
    setup_secret(client)
    source = ('公开\n\n| 项目 | 值 |\n|---|---|\n'
              '| 甲 | [replyview]EXTRA-PRIVATE[/replyview] | EXTRA-PUBLIC |')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200 and 'EXTRA-PRIVATE' in preview.json()['html']
    assert 'EXTRA-PUBLIC' in preview.json()['html']
    reader = login(client, 'qiao.bei@outside.example')
    post = find_post(client, reader)
    assert 'EXTRA-PRIVATE' not in str(post) and 'EXTRA-PUBLIC' in str(post)
    page = client.get('/discussions/102', headers=reader)
    assert 'EXTRA-PRIVATE' not in page.text and 'EXTRA-PUBLIC' in page.text
    quote = client.get('/discussions/102/reply?postNumber=3', headers=reader)
    assert 'EXTRA-PRIVATE' not in quote.text


def test_emoji_id_and_alt_inside_restricted_source_are_not_sent_to_locked_readers(client):
    setup_secret(client)
    source = '公开 [replyview]:emoji[proof-monster-laugh]:[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    reader = login(client, 'qiao.bei@outside.example')
    author = login(client, 'lin.an@campus.example')
    for headers in ({}, reader):
        assert 'proof-monster-laugh' not in str(find_post(client, headers))
        assert '证明小怪兽开心大笑' not in client.get('/discussions/102', headers=headers).text
    assert 'proof-monster-laugh' in str(find_post(client, author))


def test_current_public_reply_required_for_body_source_and_attachment(client):
    source, attachment, number = setup_secret(client)
    reader = login(client, 'qiao.bei@outside.example')
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    path = f'/api/v1/attachments/{attachment}/content'
    for headers in ({}, reader):
        post = find_post(client, headers)
        assert 'secret-l178-token' not in str(post)
        assert '公开开头' in post['sourceMarkdown'] and '公开结尾' in post['sourceMarkdown']
        assert post['attachments'] == []
        assert client.get(path, headers=headers).status_code == 404
        assert 'secret-l178-token' not in client.get('/discussions/102', headers=headers).text
        assert 'secret-l178-token' not in client.get('/discussions/102/reply?postNumber=3', headers=headers).text
    for headers in (author, staff):
        assert find_post(client, headers)['sourceMarkdown'] == source
        assert client.get(path, headers=headers).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=?", (number,))
        db.commit()
    assert find_post(client, reader)['sourceMarkdown'] == source
    assert client.get(path, headers=reader).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (number,))
        db.commit()
    assert 'secret-l178-token' not in str(find_post(client, reader))
    assert client.get(path, headers=reader).status_code == 404


def test_restricted_attachment_link_is_not_exposed_by_source_or_quotes(client):
    _, attachment, pending = setup_secret(client)
    label = 'PRIVATE-LINK-LABEL.pdf'
    path = f'/api/v1/attachments/{attachment}/content'
    source = f'公开前 [{label}]({path}) 和 {path} [replyview]PRIVATE-BODY[/replyview] 公开后'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    reader = login(client, 'qiao.bei@outside.example')
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    quote = client.post('/api/v1/discussions/101/replies', headers=author, json={
        'sourceMarkdown': '引用含附件的原楼', 'intentId': 'attachment-link-quote-01',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': label}})
    assert quote.status_code == 200
    for headers in ({}, reader):
        post = find_post(client, headers)
        assert '公开前' in post['sourceMarkdown'] and '公开后' in post['sourceMarkdown']
        assert label not in str(post) and attachment not in str(post) and 'PRIVATE-BODY' not in str(post)
        html = client.get('/discussions/102', headers=headers).text
        assert label not in html and attachment not in html
        reply = client.get('/discussions/102/reply?postNumber=3', headers=headers).text
        assert label not in reply and attachment not in reply
        quote_posts = client.get('/api/v1/discussions/101', headers=headers).json()['posts']
        quoted = next(item for item in quote_posts if item['postNumber'] == quote.json()['postNumber'])
        assert quoted['quoteRef']['excerpt'] is None
        preview = client.post('/api/v1/content/preview', headers=headers, json={'sourceMarkdown': ':floor[102:3:1]:'}).json()
        assert label not in str(preview) and attachment not in str(preview)
    for headers in (author, staff):
        assert find_post(client, headers)['sourceMarkdown'] == source
        assert client.get(path, headers=headers).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=?", (pending,))
    assert find_post(client, reader)['sourceMarkdown'] == source
    assert client.get(path, headers=reader).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (pending,))
    assert label not in str(find_post(client, reader))


def test_restricted_attachment_links_redact_nested_labels_and_leave_other_text(client):
    _, attachment, _ = setup_secret(client)
    path = f'/api/v1/attachments/{attachment}/content'
    unrelated = '/api/v1/attachments/file-not-associated/content'
    source = (f'保留甲 ![嵌套[PRIVATE-ALT]图](<{path}?download=1>) 保留乙 '
              f'[另一个PRIVATE-LABEL]({path} "说明") {unrelated} '
              f'[replyview]PRIVATE-BODY[/replyview] 保留丙')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert all(text in post['sourceMarkdown'] for text in ('保留甲', '保留乙', '保留丙', unrelated))
    assert 'PRIVATE-ALT' not in str(post) and 'PRIVATE-LABEL' not in str(post) and attachment not in str(post)
    author = login(client, 'lin.an@campus.example')
    assert find_post(client, author)['sourceMarkdown'] == source


def test_restricted_attachment_markdown_label_can_span_lines(client):
    _, attachment, _ = setup_secret(client)
    path = f'/api/v1/attachments/{attachment}/content'
    source = f'公开前\n![PRIVATE-MULTILINE\n文件]({path})\n公开后 [replyview]秘密[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert '公开前' in post['sourceMarkdown'] and '公开后' in post['sourceMarkdown']
    assert 'PRIVATE-MULTILINE' not in str(post) and attachment not in str(post)


def test_quote_does_not_expose_attachment_label_split_by_restricted_markup(client):
    _, attachment, _ = setup_secret(client)
    path = f'/api/v1/attachments/{attachment}/content'
    source = f'[PRIVATE-LEFT[replyview]PRIVATE-BODY[/replyview]PRIVATE-RIGHT]({path}) 后续公开'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    reply = client.get('/discussions/102/reply?postNumber=3').text
    inline = client.post('/api/v1/content/preview', json={'sourceMarkdown': ':floor[102:3:1]:'}).text
    for value in ('PRIVATE-LEFT', 'PRIVATE-RIGHT', 'PRIVATE-BODY', attachment):
        assert value not in reply and value not in inline


def test_quote_after_restricted_attachment_uses_real_public_text(client):
    _, attachment, _ = setup_secret(client)
    path = f'/api/v1/attachments/{attachment}/content'
    source = f'[PRIVATE-LABEL]({path})[replyview]秘密[/replyview]可公开引用'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    reader = login(client, 'qiao.bei@outside.example')
    page = client.get('/discussions/102/reply?postNumber=3', headers=reader)
    assert '可公开引用' in page.text and 'PRIVATE-LABEL' not in page.text
    result = client.post('/api/v1/discussions/101/replies', headers=reader, json={
        'sourceMarkdown': '引用公开文字', 'intentId': 'attachment-public-quote-01',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': '可公开引用'}})
    assert result.status_code == 200
    items = client.get('/api/v1/discussions/101').json()['posts']
    quote = next(item['quoteRef'] for item in items if item['postNumber'] == result.json()['postNumber'])
    assert quote['excerpt'] == '可公开引用' and not quote.get('sourceChanged')


def test_restricted_attachment_filename_and_encoded_identifier_stay_private(client):
    _, attachment, _ = setup_secret(client)
    name = 'PRIVATE-FILE-NAME.pdf'
    encoded_id = attachment.replace('-', '%2D', 1)
    source = (f'公开说明 {name} [下载链接](/api/v1/attachments/{encoded_id}/content) '
              f'[replyview]秘密[/replyview] 后续公开')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE attachments SET name=? WHERE id=?', (name, attachment))
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert '公开说明' in post['sourceMarkdown'] and '后续公开' in post['sourceMarkdown']
    assert name not in str(post) and encoded_id not in str(post)
    quote = client.get('/discussions/102/reply?postNumber=3').text
    assert name not in quote and encoded_id not in quote
    author = login(client, 'lin.an@campus.example')
    assert find_post(client, author)['sourceMarkdown'] == source


def test_restricted_identifier_is_hidden_inside_a_larger_token(client):
    _, attachment, _ = setup_secret(client)
    source = f'公开 x{attachment}suffix [replyview]秘密[/replyview] 结束'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert attachment not in str(post) and '公开' in post['sourceMarkdown'] and '结束' in post['sourceMarkdown']


def test_restricted_link_with_fully_encoded_identifier_is_hidden(client):
    _, attachment, _ = setup_secret(client)
    encoded_id = ''.join(f'%{ord(char):02X}' for char in attachment)
    source = (f'公开开始 [PRIVATE-LABEL](&#47;api&#47;v1&#47;attachments&#47;{encoded_id}/content) '
              '[replyview]秘密[/replyview] 公开结束')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert '公开开始' in post['sourceMarkdown'] and '公开结束' in post['sourceMarkdown']
    assert 'PRIVATE-LABEL' not in str(post) and encoded_id not in str(post)


def test_withdrawn_attachment_metadata_stays_hidden_without_changing_api_shape(client):
    _, attachment, _ = setup_secret(client)
    name = 'PRIVATE-WITHDRAWN.pdf'
    source = f'公开 {name} [replyview]秘密[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachments SET name=?,state='withdrawn' WHERE id=?", (name, attachment))
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    guest = find_post(client)
    assert name not in str(guest) and guest['attachments'] == []
    author = login(client, 'lin.an@campus.example')
    own = find_post(client, author)
    assert own['sourceMarkdown'] == source and all(item['id'] != attachment for item in own['attachments'])
    assert '_state' not in str(own)


def test_overlapping_attachment_references_do_not_corrupt_public_text(client):
    _, attachment, _ = setup_secret(client)
    path = f'/api/v1/attachments/{attachment}/content'
    source = f'公开甲 [PRIVATE-LABEL]({path}?next={path}) 公开乙 [replyview]秘密[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert '公开甲' in post['sourceMarkdown'] and '公开乙' in post['sourceMarkdown']
    assert 'PRIVATE-LABEL' not in str(post) and attachment not in str(post)


@pytest.mark.parametrize('name', ['a.c', '数学证明.pdf'])
def test_restricted_attachment_filename_variants_do_not_hide_other_urls(client, name):
    _, attachment, _ = setup_secret(client)
    encoded = quote(name, safe='')
    source = f'公开{name}和{encoded}，网址 https://a.com [replyview]秘密[/replyview]'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE attachments SET name=? WHERE id=?', (name, attachment))
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
    post = find_post(client)
    assert '公开' + name not in post['sourceMarkdown'] and '和' + encoded not in post['sourceMarkdown']
    assert 'https://a.com' in post['sourceMarkdown']


def test_system_quote_never_leaks_hidden_excerpt_to_nonreader(client):
    _, _, number = setup_secret(client)
    reader = login(client, 'qiao.bei@outside.example')
    author = login(client, 'lin.an@campus.example')
    bad = client.post('/api/v1/discussions/102/replies', headers=reader, json={
        'sourceMarkdown': '引用验证', 'intentId': 'hidden-quote-denied-l178',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': 'secret-l178-token'},
    })
    assert bad.status_code == 422 and 'secret-l178-token' not in bad.text
    quoted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '合成引用回复', 'intentId': 'hidden-quote-allowed-l178',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': 'secret-l178-token'},
    })
    assert quoted.status_code == 200
    reply_number = quoted.json()['postNumber']
    assert find_post(client, {}, reply_number)['quoteRef']['excerpt'] is None
    assert 'secret-l178-token' not in client.get('/discussions/102').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=?", (number,))
        db.commit()
    assert find_post(client, reader, reply_number)['quoteRef']['excerpt'] == 'secret-l178-token'


def test_cross_topic_quote_checks_source_topic_not_destination(client):
    setup_secret(client)
    reader = login(client, 'qiao.bei@outside.example')
    author = login(client, 'lin.an@campus.example')
    other = client.post('/api/v1/discussions/101/replies', headers=reader, json={
        'sourceMarkdown': '另一主题已有公开回复', 'intentId': 'other-topic-public-l178',
    })
    assert other.status_code == 200 and other.json()['state'] == 'published'
    quote = client.post('/api/v1/discussions/101/replies', headers=author, json={
        'sourceMarkdown': '引用另一主题', 'intentId': 'hidden-cross-quote-l178',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': 'secret-l178-token'},
    })
    assert quote.status_code == 200
    posts = client.get('/api/v1/discussions/101', headers=reader).json()['posts']
    item = next(post for post in posts if post['postNumber'] == quote.json()['postNumber'])
    assert item['quoteRef']['excerpt'] is None
    assert 'secret-l178-token' not in str(item)


def test_correction_to_restricted_content_revokes_existing_attachment_and_quote(client):
    _, attachment, _ = setup_secret(client)
    author = login(client, 'lin.an@campus.example')
    reader = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET source_markdown='先前公开的摘录' WHERE topic_id=102 AND post_number=3")
        db.commit()
    created = client.post('/api/v1/discussions/101/replies', headers=author, json={
        'sourceMarkdown': '引用旧内容', 'intentId': 'hidden-correction-quote-l178',
        'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': '先前公开的摘录'},
    })
    assert created.status_code == 200
    assert client.get(f'/api/v1/attachments/{attachment}/content', headers=reader).status_code == 200
    version = find_post(client, author)['version']
    correction = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json={
        'sourceMarkdown': '公开 [replyview]先前公开的摘录[/replyview]', 'reason': '更正可见范围',
        'expectedVersion': version, 'intentId': 'hidden-correction-l178',
    })
    assert correction.status_code == 200 and correction.json()['state'] == 'published'
    assert client.get(f'/api/v1/attachments/{attachment}/content', headers=reader).status_code == 404
    posts = client.get('/api/v1/discussions/101', headers=reader).json()['posts']
    quote = next(post['quoteRef'] for post in posts if post['postNumber'] == created.json()['postNumber'])
    assert quote['excerpt'] is None
    assert '先前公开的摘录' not in str(quote)


def test_author_preview_matches_author_published_body(client):
    setup_secret(client)
    author = login(client, 'lin.an@campus.example')
    source = '公开 [replyview]隐藏的 \\(x+1\\)[/replyview] 结尾'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200
    created = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': source, 'intentId': 'hidden-preview-parity-l178',
    })
    assert created.status_code == 200
    post = find_post(client, author, created.json()['postNumber'])
    assert post['sourceMarkdown'] == source
    assert post['blocks'] == preview.json()['blocks']
    assert '[replyview]' not in preview.json()['html']
    assert '隐藏的' in preview.json()['html']
    assert '回复后可见' in preview.json()['html']
    assert '隐藏的' not in str(find_post(client, {}, created.json()['postNumber']))


def test_deep_replyview_preview_does_not_crash(client):
    source = '[replyview]' * 1200 + '深层内容' + '[/replyview]' * 1200
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200


@pytest.mark.parametrize('source', [
    '公开[replyview]secret-l178-token',
    '公开[/replyview]secret-l178-token',
    '公开[replyview]外层[replyview]secret-l178-token[/replyview]继续[/replyview]结束',
    '公开[REPLYVIEW]secret-l178-token[/ReplyView]结束',
    '代码里 `\\(x\\)` [replyview]secret-l178-token[/replyview]结束',
])
def test_malformed_and_nested_tags_fail_closed(client, source):
    setup_secret(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3', (source,))
        db.commit()
    assert 'secret-l178-token' not in str(find_post(client))


def test_search_does_not_reveal_secret_even_with_stale_index(client):
    from site_app.db import reindex

    setup_secret(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        db.execute("UPDATE posts SET source_markdown='公开 [replyview]secret-l178-token[/replyview]' WHERE topic_id=102 AND post_number=1")
        reindex(db)
        db.commit()
        indexed = db.execute("SELECT body FROM search_doc WHERE doc_key='discussion:102'").fetchone()[0]
        assert 'secret-l178-token' not in indexed
        db.execute("UPDATE search_doc SET body='secret-l178-token' WHERE doc_key='discussion:102'")
        db.execute("UPDATE search_fts SET body='secret-l178-token' WHERE doc_key='discussion:102'")
        db.commit()
    response = client.get('/api/v1/search', params={'q': 'secret-l178-token', 'scope': 'discussion'})
    assert response.status_code == 200
    assert all(item['id'] != '102' for item in response.json()['items'])


def test_returned_topic_does_not_expose_another_authors_source(client):
    reader = login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET author_id='user-b',state='needs_revision' WHERE id=102")
        db.execute("UPDATE posts SET author_id='user-a',source_markdown='[replyview]secret-l178-token[/replyview]' WHERE topic_id=102 AND post_number=1")
        db.commit()
    response = client.get('/api/v1/me/posts', headers=reader)
    assert response.status_code == 200
    assert 'secret-l178-token' not in response.text
