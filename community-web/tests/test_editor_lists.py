import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.textutil import parse_blocks, render_blocks


def test_simple_lists_render_semantically_and_keep_readable_legacy_blocks():
    source = '前文\n\n- 中文 **重点**\n- 公式 \\(x+1\\) 和 `代码`\n\n3. 第三\n4. [仓库](https://github.com/example/repo)'
    blocks = parse_blocks(source)
    rendered = render_blocks(blocks)
    assert '<ul>' in rendered and '</ul>' in rendered and rendered.count('<li>') == 4
    assert '<ol start="3">' in rendered and '<strong>重点</strong>' in rendered
    assert 'class="formula-src">x+1' in rendered and '<code>代码</code>' in rendered
    assert 'href="https://github.com/example/repo"' in rendered
    assert all(block['type'] in {'paragraph', 'formula', 'code'} for block in blocks)
    legacy = [''.join(item['text'] for item in block['inlines']) for block in blocks if block['type'] == 'paragraph']
    assert any(value.startswith('- 中文') for value in legacy)
    assert any(value.startswith('3. 第三') for value in legacy)


def test_code_formula_and_nested_lists_do_not_lose_content():
    source = ('```md\n- `$$x$$`\n```\n\n$$\n- x\n$$\n\n'
              '- 外层\n  - 内层\n- 收尾\n\n- [x](javascript:alert(1))\n- <img src=x onerror=alert(1)>')
    blocks = parse_blocks(source)
    rendered = render_blocks(blocks)
    assert '<pre' in rendered and '- `$$x$$`' in rendered
    assert any(block['type'] == 'formula' and '- x' in block['text'] for block in blocks)
    assert all(value in rendered for value in ['外层', '内层', '收尾'])
    assert '<img' not in rendered and '&lt;img' in rendered and 'href="javascript:' not in rendered


def test_restricted_list_preserves_author_markup_and_unrevealed_redaction():
    from site_app.reply_visibility import visible_source
    source = '[replyview]\n\n- 秘密甲\n- 秘密乙\n\n[/replyview]'
    author = render_blocks(parse_blocks(visible_source(source, True)))
    guest = render_blocks(parse_blocks(visible_source(source, False)))
    assert '<ul>' in author and '秘密甲' in author and '秘密乙' in author
    assert '秘密甲' not in guest and '秘密乙' not in guest and '回复后可见' in guest


def test_lists_keep_outer_styles_and_inline_restrictions():
    from site_app.reply_visibility import visible_source
    source = '[color=#c44536]前文\n\n- 公开 [replyview]SECRET-LIST[/replyview]\n- **结论**\n\n后文[/color]'
    author = render_blocks(parse_blocks(source))
    guest = render_blocks(parse_blocks(visible_source(source, False)))
    assert '<ul>' in author and 'SECRET-LIST' in author and 'color:#c44536' in author
    assert '<ul>' in guest and 'SECRET-LIST' not in guest and '回复后可见' in guest


def test_non_simple_list_and_block_formula_fall_back_without_dropping_text():
    source = '- 外层\n  - 内层\n- 最后\n\n$$\n- x + y\n$$\n\n- 段首\n  续行\n- 段尾'
    blocks = parse_blocks(source)
    output = render_blocks(blocks)
    assert all(value in output for value in ('外层', '内层', '最后', '段首', '续行', '段尾'))
    assert any(block['type'] == 'formula' and '- x + y' in block['text'] for block in blocks)


def test_ordered_list_start_zero_and_inline_floor_metadata():
    blocks = parse_blocks('0. 开始\n1. :floor[102:3:1]:')
    rendered = render_blocks(blocks)
    assert '<ol start="0">' in rendered
    assert any(item.get('floorQuote', {}).get('postNumber') == 3 for block in blocks for item in block['inlines'])


def test_multiline_inline_formula_is_not_broken_by_a_list_marker():
    source = '\\(a\n- b\\)\n\n- 正常甲\n- 正常乙'
    blocks = parse_blocks(source)
    assert any(item['type'] == 'formula' and item['text'] == 'a - b'
               for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])
    assert '正常甲' in render_blocks(blocks) and '正常乙' in render_blocks(blocks)


def test_replyview_spanning_list_items_keeps_existing_group_semantics():
    source = '- [replyview]秘密甲\n- 秘密乙[/replyview]'
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert '[replyview]' not in html and '[/replyview]' not in html
    assert '秘密甲' in html and '秘密乙' in html and '回复后可见' in html


def test_oversized_list_falls_back_without_dropping_items():
    source = '\n'.join(f'- 项目-{index}' for index in range(129))
    blocks = parse_blocks(source)
    output = render_blocks(blocks)
    assert '<ul>' not in output
    assert all(f'项目-{index}' in output for index in range(129))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'lists.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'list-preview-isolated-secret')
    with TestClient(create_app()) as instance:
        yield instance


def test_preview_publication_and_legacy_json_match(client):
    source = '清单：\n\n- 推导 \\(x+1\\)\n- **结论**'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200 and '<ul>' in preview.json()['html']
    login = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
    reply = client.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + login['token']},
                        json={'sourceMarkdown': source, 'intentId': 'list-preview-publication-01'})
    assert reply.status_code == 200
    post = next(item for item in client.get('/api/v1/discussions/102').json()['posts']
                if item['postNumber'] == reply.json()['postNumber'])
    assert post['sourceMarkdown'] == source
    assert post['blocks'] == preview.json()['blocks']
    assert render_blocks(post['blocks']) == preview.json()['html']
