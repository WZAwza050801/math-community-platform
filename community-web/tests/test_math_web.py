import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.textutil import parse_blocks, render_blocks


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as test_client:
        yield test_client


def test_discussion_loads_local_math_assets_and_keeps_source_fallback(client):
    page = client.get('/discussions/102')
    assert page.status_code == 200
    assert '/static/vendor/katex/katex.min.css' in page.text
    assert '/static/vendor/katex/katex.min.js' in page.text
    assert '/static/math-render.js' in page.text
    assert '<code class="formula-src">' in page.text
    for path in ('/static/vendor/katex/katex.min.css', '/static/vendor/katex/katex.min.js', '/static/math-render.js'):
        assert client.get(path).status_code == 200


def test_source_markup_escapes_html_and_preserves_literal_code_and_money():
    blocks = parse_blocks('金额 $100。 `\\(x\\)`\n\n$$<img src=x onerror=alert(1)>$$')
    rendered = render_blocks(blocks)
    assert '$100' in rendered and '<code>\\(x\\)</code>' in rendered
    assert '&lt;img src=x onerror=alert(1)&gt;' in rendered
    assert '<img' not in rendered


def test_display_delimiters_inside_inline_code_remain_literal():
    source = '代码 `$$x^2$$` 是例子，金额 $100。\n\n$$y^2$$\n\n```tex\n$$z^2$$\n```'
    blocks = parse_blocks(source)
    assert blocks == [
        {'type': 'paragraph', 'inlines': [
            {'type': 'text', 'text': '代码 '}, {'type': 'code', 'text': '$$x^2$$'},
            {'type': 'text', 'text': ' 是例子，金额 $100。'}]},
        {'type': 'formula', 'display': True, 'text': 'y^2'},
        {'type': 'code', 'text': '$$z^2$$'},
    ]
    rendered = render_blocks(blocks)
    assert '<code>$$x^2$$</code>' in rendered
    assert '<pre class="code-block"><code>$$z^2$$</code></pre>' in rendered
    assert rendered.count('class="formula-src"') == 1


def test_multiline_inline_code_and_separate_paragraph_formulas():
    wrapped_code = parse_blocks('`code\n$$x$$`')
    assert wrapped_code == [{'type': 'paragraph', 'inlines': [{'type': 'code', 'text': 'code $$x$$'}]}]
    separate = parse_blocks('未闭合 `code\n\n$$y$$\n\n尾部 ` 字符')
    assert any(block['type'] == 'formula' and block['text'] == 'y' for block in separate)


def test_preview_matches_published_reply_without_exposing_or_storing_draft(client):
    import sqlite3

    source = '私有预览内容 <img src=x onerror=alert(1)>，金额 $100。 `$$x$$`\n\n$$y^2$$'
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        before = conn.execute('SELECT COUNT(*) FROM posts').fetchone()[0]
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200
    assert preview.headers['cache-control'] == 'private, no-store'
    assert '&lt;img' in preview.json()['html'] and '<img' not in preview.json()['html']
    assert '<code>$$x$$</code>' in preview.json()['html'] and '$100' in preview.json()['html']
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM posts').fetchone()[0] == before
    assert source not in client.get('/api/v1/home').text
    login = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
    reply = client.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + login['token']},
                        json={'sourceMarkdown': source, 'intentId': 'preview-parity-reply'})
    assert reply.status_code == 200, reply.text
    number = reply.json()['postNumber']
    detail = client.get('/api/v1/discussions/102', params={'postNumber': number}).json()
    published = next(post for post in detail['posts'] if post['postNumber'] == number)
    assert render_blocks(published['blocks']) == preview.json()['html']
    assert published['blocks'] == preview.json()['blocks']


def test_formatted_math_preview_and_published_blocks_match(client):
    source = r'混排 **重点 \(x+1\)**、[u]说明[/u]，`**源码**`。' + '\n\n' + \
        '[align=center][size=24][color=#c44536]结论\n\n$$x^2$$\n\n完毕[/color][/size][/align]'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source}).json()
    login = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
    response = client.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + login['token']},
                           json={'sourceMarkdown': source, 'intentId': 'format-preview-parity-l178'})
    assert response.status_code == 200
    published = next(post for post in client.get('/api/v1/discussions/102').json()['posts']
                     if post['postNumber'] == response.json()['postNumber'])
    assert published['sourceMarkdown'] == source
    assert published['blocks'] == preview['blocks']
    assert render_blocks(published['blocks']) == preview['html']
    assert '<strong>' in preview['html'] and '<u>' in preview['html'] and 'formula-src' in preview['html']
    assert 'editor-align-center' in preview['html'] and 'font-size:24px' in preview['html'] and 'color:#c44536' in preview['html']


def test_media_preview_matches_the_published_reply(client):
    source = ('混排图片 ![图](https://example.org/a.png) 和推导 \\(x+1\\)。 '
              '[video]https://example.org/a.mp4[/video] [audio]https://example.org/a.mp3[/audio] '
              '[bili]BV1bU4y1c7it?p=2[/bili]')
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source}).json()
    login = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
    response = client.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + login['token']},
                           json={'sourceMarkdown': source, 'intentId': 'media-preview-parity-l178'})
    assert response.status_code == 200
    post = next(item for item in client.get('/api/v1/discussions/102').json()['posts']
                if item['postNumber'] == response.json()['postNumber'])
    assert post['blocks'] == preview['blocks']
    assert render_blocks(post['blocks']) == preview['html']
    # W8-07：图片直接显示；视频、音频和 B 站默认只给同意加载按钮与链接。
    for marker in ('<img ', 'data-load-media="video"', 'data-load-media="audio"', 'data-bili-player='):
        assert marker in preview['html']
    assert '<video ' not in preview['html'] and '<audio ' not in preview['html']
    assert '<iframe' not in preview['html']


@pytest.mark.parametrize('payload', [{}, {'sourceMarkdown': None}, {'sourceMarkdown': 5}, {'sourceMarkdown': 'x' * 50001}])
def test_preview_rejects_invalid_or_oversized_input_without_echo(client, payload):
    response = client.post('/api/v1/content/preview', json=payload)
    assert response.status_code == 422
    assert response.headers['cache-control'] == 'private, no-store'
    assert 'x' * 100 not in response.text


def test_preview_rejects_unpaired_surrogate_without_server_error(client):
    response = client.post('/api/v1/content/preview', content=b'{"sourceMarkdown":"\\ud800"}',
                           headers={'Content-Type': 'application/json'})
    assert response.status_code == 422 and response.headers['cache-control'] == 'private, no-store'


def test_preview_rejects_excessively_nested_json_without_echo(client):
    response = client.post('/api/v1/content/preview', content=('[' * 2000 + ']' * 2000).encode(),
                           headers={'Content-Type': 'application/json'})
    assert response.status_code in (400, 422) and response.headers['cache-control'] == 'private, no-store'


def test_composition_and_reply_pages_offer_non_submitting_preview(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    for url in ('/communities/number-theory/compose', '/discussions/102/reply?postNumber=3', '/account/posts'):
        response = client.get(url)
        assert response.status_code == 200
        assert '/static/content-preview.js' in response.text
    for url in ('/communities/number-theory/compose', '/discussions/102/reply?postNumber=3'):
        assert 'data-content-preview' in client.get(url).text


def test_returned_revision_form_has_its_own_preview(client):
    import sqlite3

    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE topics SET state = 'needs_revision' WHERE id = 102 AND author_id = 'user-a'")
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    page = client.get('/account/posts')
    assert page.status_code == 200
    assert 'name="sourceMarkdown"' in page.text and 'data-content-preview' in page.text
