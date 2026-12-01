from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.publication_notifications import _public_mentioned_handles
from site_app.textutil import parse_blocks, render_blocks


def inlines(source):
    return [item for block in parse_blocks(source) if block['type'] == 'paragraph' for item in block['inlines']]


def test_pasted_http_links_are_clickable_without_absorbing_punctuation():
    source = '源码 https://github.com/ZJU-CC98/Forum/issues/123?view=full#issue，文档 (https://example.org/a_(b)).'
    items = inlines(source)
    links = [item for item in items if item['type'] == 'link']
    assert [item['href'] for item in links] == [
        'https://github.com/ZJU-CC98/Forum/issues/123?view=full#issue', 'https://example.org/a_(b)']
    assert ''.join(item['text'] for item in items) == source
    output = render_blocks(parse_blocks(source))
    assert '<a href="https://github.com/ZJU-CC98/Forum/issues/123?view=full#issue">' in output
    assert 'https://example.org/a_(b)</a>).' in output


@pytest.mark.parametrize('source', [
    '代码 `https://example.org/private` 保持源码',
    r'公式 \(\text{https://example.org/private}\) 保持公式',
    r'转义 https\://example.org/private 不自动链接',
    '邮箱 user@example.org，普通域名 example.org，ftp://example.org/file',
    '不可用 javascript:alert(1) 以及 https://user:pass@example.org/private',
])
def test_non_web_or_protected_text_does_not_gain_a_link(source):
    assert not [item for item in inlines(source) if item['type'] == 'link']


def test_explicit_link_and_escaped_html_are_not_nested_or_executable():
    source = '[已有链接](https://example.org) **https://github.com/org/repo** <script>alert(1)</script>'
    output = render_blocks(parse_blocks(source))
    assert output.count('<a ') == 2
    assert '<a href="https://example.org">已有链接</a>' in output
    assert '<strong><a href="https://github.com/org/repo">' in output
    assert '<script>' not in output and '&lt;script&gt;' in output


@pytest.mark.parametrize('source', [
    'https://user:pass@example.org/private',
    'ftp://example.org/file 和 mailto:user@example.org',
    '不是网址 example.org 和 user@example.org',
])
def test_unlinked_input_remains_visible_without_generated_markdown(source):
    items = inlines(source)
    assert not [item for item in items if item['type'] == 'link']
    assert ''.join(item['text'] for item in items) == source


def test_unicode_url_and_html_escaping():
    source = '查看 https://example.org/数学?x=1&y=2。'
    items = inlines(source)
    link = next(item for item in items if item['type'] == 'link')
    assert link['href'].endswith('?x=1&y=2')
    assert '。' not in link['text'] and ''.join(item['text'] for item in items) == source
    output = render_blocks(parse_blocks(source))
    assert 'x=1&amp;y=2' in output and '</a>。' in output


def test_autolink_candidate_limit_falls_back_to_complete_text():
    one = 'https://example.org/page'
    within = ' '.join([one] * 256)
    assert len([item for item in inlines(within) if item['type'] == 'link']) == 256
    over = ' '.join([one] * 257)
    items = inlines(over)
    assert not [item for item in items if item['type'] == 'link']
    assert ''.join(item['text'] for item in items) == over


def test_many_code_urls_do_not_disable_one_prose_url():
    source = '`' + 'http:// ' * 300 + '` https://example.org/page'
    items = inlines(source)
    links = [item['href'] for item in items if item['type'] == 'link']
    assert links == ['https://example.org/page']


def test_url_path_does_not_generate_a_mention_notification():
    assert _public_mentioned_handles('仓库 https://example.org/@wei-wei 和 @jiang-he') == ['jiang-he']


def test_concurrent_parsing_keeps_distinct_urls_isolated():
    def parse(index):
        url = f'https://example.org/independent-{index}?version={index}'
        items = inlines('前文 ' + url + '，后文')
        return url, [item['href'] for item in items if item['type'] == 'link']
    with ThreadPoolExecutor(max_workers=8) as pool:
        pairs = list(pool.map(parse, range(160)))
    assert all(links == [url] for url, links in pairs)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'autolinks.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-autolink-secret')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='user-u'")
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_autolink_preview_post_quotes_and_reply_visibility(client):
    actor = login(client, 'qiao.bei@outside.example')
    reader = login(client, 'wei.wei@campus.example')
    staff = login(client, 's1@campus.example')
    public = 'https://github.com/discourse/discourse'
    secret = 'https://example.org/private-link-token-7b28'
    source = f'公开 {public}，受限 [replyview]{secret}[/replyview]，代码 `https://example.org/code`。'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200
    response = client.post('/api/v1/discussions/102/replies', headers=actor,
                           json={'sourceMarkdown': source, 'intentId': 'autolink-private-post-01'})
    assert response.status_code == 200 and response.json()['state'] == 'published'
    number = response.json()['postNumber']
    quote = client.post('/api/v1/discussions/102/replies', headers=actor,
                        json={'sourceMarkdown': '引用本楼', 'intentId': 'autolink-private-quote-01',
                              'quoteRef': {'topicId': 102, 'postNumber': number, 'excerpt': secret}})
    assert quote.status_code == 200
    quote_number = quote.json()['postNumber']

    def get_post(headers, floor):
        data = client.get('/api/v1/discussions/102', headers=headers).json()
        return next(item for item in data['posts'] if item['postNumber'] == floor)

    own = get_post(actor, number)
    assert own['sourceMarkdown'] == source and own['blocks'] == preview.json()['blocks']
    assert any(item.get('href') == secret for block in own['blocks'] if block['type'] == 'paragraph'
               for item in block['inlines'])
    for headers in ({}, reader):
        post = get_post(headers, number)
        assert secret not in str(post) and public in str(post)
        assert secret not in client.get('/discussions/102', headers=headers).text
        assert get_post(headers, quote_number)['quoteRef']['excerpt'] is None
    forbidden = client.post('/api/v1/discussions/102/replies', headers=reader,
                            json={'sourceMarkdown': '不能引用隐藏网址', 'intentId': 'autolink-private-denied-01',
                                  'quoteRef': {'topicId': 102, 'postNumber': number, 'excerpt': secret}})
    assert forbidden.status_code == 422 and secret not in forbidden.text
    unlocked = client.post('/api/v1/discussions/102/replies', headers=reader,
                           json={'sourceMarkdown': '公开回复解锁', 'intentId': 'autolink-private-unlock-01'})
    assert unlocked.status_code == 200 and unlocked.json()['state'] == 'published'
    assert secret in str(get_post(reader, number))
    assert get_post(reader, quote_number)['quoteRef']['excerpt'] == secret
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic_version = db.execute('SELECT version FROM topics WHERE id=102').fetchone()[0]
        post_version = db.execute('SELECT version FROM posts WHERE id=?', (unlocked.json()['postId'],)).fetchone()[0]
    withdrawn = client.post(f"/api/v1/staff/discussions/102/posts/{unlocked.json()['postNumber']}/actions",
                            headers=staff, json={'action': 'withdraw', 'reason': '撤回公开回复',
                            'expectedVersion': topic_version, 'expectedPostVersion': post_version,
                            'intentId': 'autolink-private-withdraw-01'})
    assert withdrawn.status_code == 200
    assert secret not in str(get_post(reader, number))
    assert get_post(reader, quote_number)['quoteRef']['excerpt'] is None
