import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.textutil import parse_blocks


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'inline-quotes.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'inline-quotes-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET author_id='user-b',state='published',version=1, "
                       "source_markdown='[replyview]SECRET-QUOTED-SOURCE[/replyview]' "
                       'WHERE topic_id=102 AND post_number=3')
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number>1 AND author_id='user-u'")
        yield instance


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + result.json()['token']}


def preview(client, source, headers=None):
    response = client.post('/api/v1/content/preview', headers=headers or {}, json={'sourceMarkdown': source})
    assert response.status_code == 200
    return response.json()


def test_inline_reference_parses_only_in_prose():
    marker = ':floor[102:3:1]:'
    blocks = parse_blocks(f'前文 {marker} 后文 `{marker}` \\(\\text{{{marker}}}\\)')
    inlines = blocks[0]['inlines']
    assert [item['floorQuote'] for item in inlines if 'floorQuote' in item] == [
        {'topicId': 102, 'postNumber': 3, 'version': 1}]
    assert any(item['type'] == 'code' and item['text'] == marker for item in inlines)
    assert any(item['type'] == 'formula' and marker in item['text'] for item in inlines)


def test_inline_reference_does_not_break_explicit_links_or_invalid_numbers():
    marker = ':floor[102:3:1]:'
    blocks = parse_blocks(f'[链接 {marker}](https://example.org) :floor[9223372036854775808:3:1]:')
    items = blocks[0]['inlines']
    assert not any('floorQuote' in item for item in items)
    assert any(item['type'] == 'link' and marker in item['text'] for item in items)
    assert '9223372036854775808' in ''.join(item['text'] for item in items)


def test_inline_reference_does_not_split_bare_url():
    marker = ':floor[102:3:1]:'
    items = parse_blocks(f'https://example.org/{marker} 中文，{marker}')[0]['inlines']
    assert items[0]['type'] == 'link' and items[0]['text'] == f'https://example.org/{marker}'
    assert sum('floorQuote' in item for item in items) == 1


def test_inline_reference_after_parenthesized_url_is_still_a_reference():
    items = parse_blocks('(https://example.org):floor[102:3:1]:')[0]['inlines']
    assert any(item['type'] == 'link' and item['text'] == 'https://example.org' for item in items)
    assert sum('floorQuote' in item for item in items) == 1


def test_inline_reference_preview_checks_source_visibility_and_version(client):
    marker = ':floor[102:3:1]:'
    source = f'前文 {marker} 后文'
    guest = preview(client, source)
    assert 'SECRET-QUOTED-SOURCE' not in str(guest)
    assert '第 3 楼' in guest['html'] and '/discussions/102?postNumber=3#post-3' in guest['html']
    author = login(client, 'qiao.bei@outside.example')
    visible = preview(client, source, author)
    assert 'SECRET-QUOTED-SOURCE' in visible['html']
    assert '乔北' in visible['html'] and '2026-' in visible['html']
    reader = login(client, 'wei.wei@campus.example')
    assert 'SECRET-QUOTED-SOURCE' not in str(preview(client, source, reader))
    staff = login(client, 's1@campus.example')
    assert 'SECRET-QUOTED-SOURCE' in preview(client, source, staff)['html']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                   "VALUES (987650,102,987650,'user-u','待审','pending','2026-11-29T00:00:00Z',1)")
    assert 'SECRET-QUOTED-SOURCE' not in str(preview(client, source, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE id=987650")
    assert 'SECRET-QUOTED-SOURCE' in preview(client, source, reader)['html']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE id=987650")
    assert 'SECRET-QUOTED-SOURCE' not in str(preview(client, source, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET version=2,source_markdown='NEW-QUOTED-SOURCE' WHERE topic_id=102 AND post_number=3")
    changed = preview(client, source, author)
    assert '原楼内容已变化' in changed['html'] and 'NEW-QUOTED-SOURCE' not in str(changed)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    withdrawn = preview(client, source, author)
    assert '引用来源已撤下或不可用' in withdrawn['html'] and '乔北' not in withdrawn['html']


@pytest.mark.parametrize('hide', ['topic', 'community', 'floor'])
def test_inline_reference_never_leaks_hidden_target_metadata(client, hide):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if hide == 'topic':
            db.execute("UPDATE topics SET visibility='private' WHERE id=102")
        elif hide == 'community':
            db.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=102)")
        else:
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    data = preview(client, ':floor[102:3:1]:')
    assert '引用来源已撤下或不可用' in data['html']
    assert 'SECRET-QUOTED-SOURCE' not in str(data) and '乔北' not in str(data)


def test_inline_reference_limit_preserves_source_and_avoids_unbounded_resolution(client):
    source = ' '.join([':floor[102:3:1]:'] * 33)
    author = login(client, 'qiao.bei@outside.example')
    data = preview(client, source, author)
    assert data['html'].count('SECRET-QUOTED-SOURCE') == 32
    assert '引用数量过多' in data['html']
    response = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': source, 'intentId': 'inline-quote-limit-01'})
    assert response.status_code == 200
    post = next(p for p in client.get('/api/v1/discussions/102', headers=author).json()['posts']
                if p['postNumber'] == response.json()['postNumber'])
    assert post['sourceMarkdown'] == source and post['blocks'] == data['blocks']


def test_repeated_inline_references_reuse_the_permission_decision(client, monkeypatch):
    import site_app.inline_quotes as module

    original = module.can_reveal
    calls = []

    def track(*args):
        calls.append(args[2:])
        return original(*args)

    monkeypatch.setattr(module, 'can_reveal', track)
    reader = login(client, 'wei.wei@campus.example')
    result = preview(client, ' '.join([':floor[102:3:1]:'] * 32), reader)
    assert 'SECRET-QUOTED-SOURCE' not in str(result)
    assert calls == [(102, 'user-b')]


def test_inline_reference_preview_handles_forum_unavailable(client):
    data = preview(client, ':floor[102:3:1]:', {'x-demo-forum': 'down'})
    assert '引用暂时无法核对' in data['html'] and 'SECRET-QUOTED-SOURCE' not in str(data)


def test_inline_reference_publish_keeps_source_and_structured_fallback(client):
    author = login(client, 'qiao.bei@outside.example')
    marker = ':floor[102:3:1]:'
    source = f'推导开始 {marker} 然后 \\(x^2>0\\)'
    before = preview(client, source, author)
    response = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': source, 'intentId': 'inline-quote-publish-01'})
    assert response.status_code == 200
    number = response.json()['postNumber']
    post = next(item for item in client.get('/api/v1/discussions/102', headers=author).json()['posts']
                if item['postNumber'] == number)
    assert post['sourceMarkdown'] == source and post['blocks'] == before['blocks']
    items = post['blocks'][0]['inlines']
    link = next(item for item in items if item.get('floorQuote'))
    assert link['type'] == 'link' and link['href'] == '/discussions/102?postNumber=3#post-3'
    assert any(item['type'] == 'formula' for item in items)
    guest = client.get('/api/v1/discussions/102').json()['posts']
    guest_post = next(item for item in guest if item['postNumber'] == number)
    assert 'SECRET-QUOTED-SOURCE' not in str(guest_post)


def test_reference_inside_restricted_section_is_not_projected_to_guest(client):
    author = login(client, 'qiao.bei@outside.example')
    response = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '公开 [replyview]:floor[102:3:1]:[/replyview]',
        'intentId': 'inline-quote-restricted-01'})
    assert response.status_code == 200
    number = response.json()['postNumber']
    guest = client.get('/api/v1/discussions/102').json()['posts']
    post = next(item for item in guest if item['postNumber'] == number)
    assert ':floor[102:3:1]:' not in str(post)
    assert 'SECRET-QUOTED-SOURCE' not in str(post)
    assert 'floorQuote' not in str(post['blocks'])
