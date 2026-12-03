import sqlite3

import pytest

from site_app.textutil import parse_blocks, render_blocks


def test_inline_formatting_preserves_formula_code_and_compatible_nodes():
    source = r'中文 **粗体和 \(x+1\)**、*斜体*、~~删除~~、[u]下划线[/u]；`**代码**`，$100。'
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert '<strong>粗体和 ' in html
    assert 'class="formula-src">x+1' in html
    assert '<em>斜体</em>' in html
    assert '<del>删除</del>' in html
    assert '<u>下划线</u>' in html
    assert '<code>**代码**</code>' in html and '$100' in html
    assert all(item['type'] in {'text', 'code', 'link', 'formula'} for item in blocks[0]['inlines'])
    assert ''.join(item['text'] for item in blocks[0]['inlines']) == '中文 粗体和 x+1、斜体、删除、下划线；**代码**，$100。'


def test_formatting_escapes_html_and_does_not_turn_unsafe_links_into_links():
    html = render_blocks(parse_blocks(r'**<img src=x onerror=alert(1)>** `\(x\)` [坏](javascript:alert(1))'))
    assert '<img' not in html and '&lt;img' in html
    assert '<code>\\(x\\)</code>' in html
    assert 'href="javascript:' not in html


def test_web_and_github_links_and_unsupported_destinations_remain_readable():
    html = render_blocks(parse_blocks('[网页](http://example.org/a) [仓库](https://github.com/example/repo) [邮箱](mailto:a@example.org)'))
    assert 'href="http://example.org/a"' in html
    assert 'href="https://github.com/example/repo"' in html
    assert 'mailto:a@example.org' in html and 'href="mailto:' not in html


def test_size_color_and_alignment_surround_mixed_content_safely():
    source = r'[align=center][size=24][color=#a12b34]推导 **重点** \(x+1\)[/color][/size][/align]'
    blocks = parse_blocks(source)
    rendered = render_blocks(blocks)
    assert '<span class="editor-align-center">' in rendered
    assert '<span style="font-size:24px">' in rendered
    assert '<span style="color:#a12b34">' in rendered
    assert rendered.count('editor-align-center') == 1
    assert '<strong>重点</strong>' in rendered and 'formula-src">x+1' in rendered
    assert all(i['type'] in {'text', 'formula', 'link', 'code'} for i in blocks[0]['inlines'])
    assert ''.join(i['text'] for i in blocks[0]['inlines']) == '推导 重点 x+1'


def test_format_extensions_reject_bad_attributes_and_leave_code_literal():
    source = '[size=999]大[/size] [align=evil]字[/align] [color=red;display:none]危险[/color] `[size=24]源码[/size]`'
    rendered = render_blocks(parse_blocks(source))
    assert 'style="font-size:999' not in rendered and 'style="color:red' not in rendered
    assert '[size=999]' in rendered and '[align=evil]' in rendered and '[color=red;display:none]' in rendered
    assert '<code>[size=24]源码[/size]</code>' in rendered


def test_format_selection_can_cross_paragraphs_and_display_formula():
    source = '[align=center][color=#c44536]第一段\n\n第二段\n\n$$x^2$$\n\n结束[/color][/align]'
    blocks = parse_blocks(source)
    assert [block['type'] for block in blocks] == ['paragraph', 'paragraph', 'formula', 'paragraph']
    assert blocks[2]['text'] == 'x^2'
    assert all(block.get('marks', block.get('inlines', [{}])[0].get('marks')) ==
               ['align:center', 'color:#c44536'] for block in blocks)
    rendered = render_blocks(blocks)
    assert '[align=' not in rendered and '[/color]' not in rendered
    assert rendered.count('editor-align-center') == 4


def test_format_selections_keep_code_delimiters_literal():
    source = '[size=24]文字 `$$金额$$`\n\n另一段[/size]'
    blocks = parse_blocks(source)
    assert blocks[0]['inlines'][1] == {'type': 'code', 'text': '$$金额$$', 'marks': ['size:24']}
    assert '<code>$$金额$$</code>' in render_blocks(blocks)


def test_internal_marker_text_remains_literal():
    source = '[community-placeholder-0] 原样\n\n$$x$$'
    blocks = parse_blocks(source)
    assert '[community-placeholder-0]' in render_blocks(blocks)
    assert any(block['type'] == 'formula' and block['text'] == 'x' for block in blocks)


def test_selection_across_fenced_code_preserves_code_and_formats_surrounding_text():
    source = '[size=24]前文\n\n```tex\n$$x$$\n```\n\n后文[/size]'
    blocks = parse_blocks(source)
    assert [block['type'] for block in blocks] == ['paragraph', 'code', 'paragraph']
    assert blocks[1]['text'] == '$$x$$' and blocks[1]['marks'] == ['size:24']
    html = render_blocks(blocks)
    assert '[size=24]' not in html and '[/size]' not in html
    assert '$$x$$' in html and 'class="formula-src"' not in html


def test_backslash_before_block_does_not_expose_internal_marker():
    for source in ('文本\\\n\n$$x$$', '文本\\$$x$$', '文本\\\\\n\n$$x$$'):
        blocks = parse_blocks(source)
        rendered = render_blocks(blocks)
        assert 'community-placeholder' not in rendered
        assert any(block['type'] == 'formula' and block['text'] == 'x' for block in blocks)


def test_explicit_blockquote_keeps_flat_legacy_paragraphs_and_boundaries():
    source = '前文\n> 讨论问题：**如何证明** $x+1$？\n> 继续 `代码`\n>\n> 第二段\n\n后文'
    blocks = parse_blocks(source)
    rendered = render_blocks(blocks)
    assert rendered.startswith('<p>前文</p><blockquote><p>讨论问题：')
    assert '<strong>如何证明</strong>' in rendered and '<code>代码</code>' in rendered
    assert rendered.endswith('<p>第二段</p></blockquote><p>后文</p>')
    quoted = [block for block in blocks if block.get('quote')]
    assert len(quoted) == 2
    assert quoted[0]['quote'] == {'first': True, 'last': False}
    assert quoted[1]['quote'] == {'first': False, 'last': True}
    assert all(block['type'] == 'paragraph' and 'children' not in block for block in blocks)
    assert all(block['inlines'][0] == {'type': 'text', 'text': '> ', 'quoteMarker': True}
               for block in quoted)
    assert any(item['type'] == 'formula' and item['text'] == 'x+1'
               for block in quoted for item in block['inlines'])
    assert render_blocks(parse_blocks('> 一\n\n> 二')).count('<blockquote>') == 2
    assert render_blocks(parse_blocks('   >无空格')) == '<blockquote><p>无空格</p></blockquote>'


@pytest.mark.parametrize('source', [
    r'\> 转义引用', '`前\n> 行内代码\n后`', '```md\n> 围栏代码\n```',
    '    > 缩进代码', '$$a\n> b$$', '\\(a\n> b\\)',
    '> > 嵌套引用', '> 开始\n没有显式标记的续行',
    '> - 列表甲\n> - 列表乙', '> # 标题', '> a | b\n> --- | ---\n> c | d',
    '> ```text\n> 引用内代码\n> ```', '> $$a\n> b$$',
    '> [replyview]甲\n\n乙[/replyview]',
])
def test_blockquote_complex_containers_and_protected_spans_keep_existing_fallback(source):
    blocks = parse_blocks(source)
    assert not any(block.get('quote') for block in blocks)
    assert '<blockquote>' not in render_blocks(blocks)
    # Accepted quote extraction must not change the existing fallback at all.
    from site_app.textutil import _prose
    assert blocks == _prose(source, quotes=False)


def test_blockquote_bound_and_adjacent_structured_blocks_preserve_all_content():
    maximum = '\n'.join(f'> 引用-{index}' for index in range(128))
    assert '<blockquote>' in render_blocks(parse_blocks(maximum))
    oversized = maximum + '\n> 引用-128'
    fallback = render_blocks(parse_blocks(oversized))
    assert '<blockquote>' not in fallback
    assert all(f'引用-{index}' in fallback for index in range(129))
    source = ('# 标题\n\n- 列表甲\n- 列表乙\n\n> 引用 **重点**\n\n'
              '| 甲 | 乙 |\n| --- | --- |\n| 1 | 2 |\n\n> 第二块\n\n$$a>b$$')
    rendered = render_blocks(parse_blocks(source))
    assert rendered.count('<blockquote>') == rendered.count('</blockquote>') == 2
    assert '<h1>标题</h1>' in rendered and '<ul>' in rendered and '<table>' in rendered
    assert '<blockquote><p>引用 <strong>重点</strong></p></blockquote>' in rendered
    assert 'class="formula-src">a&gt;b' in rendered
    protected = parse_blocks('$$a\n> b$$\n\n\\(c\n> d\\)\n\n```md\n> code\n```\n\n> 真正引用')
    assert [block['type'] for block in protected] == ['formula', 'paragraph', 'code', 'paragraph']
    assert protected[0]['text'] == 'a\n> b'
    assert protected[1]['inlines'] == [{'type': 'formula', 'text': 'c > d'}]
    assert protected[2]['text'] == '> code'
    assert protected[3]['quote'] == {'first': True, 'last': True}


def test_blockquote_keeps_inline_code_and_formula_floor_markers_literal():
    marker = ':floor[102:3:1]:'
    blocks = parse_blocks(f'> {marker} `{marker}` \\(\\text{{{marker}}}\\)')
    assert blocks[0]['quote'] == {'first': True, 'last': True}
    items = blocks[0]['inlines']
    assert sum('floorQuote' in item for item in items) == 1
    assert any(item['type'] == 'code' and item['text'] == marker for item in items)
    assert any(item['type'] == 'formula' and marker in item['text'] for item in items)


def test_blockquote_keeps_outer_and_cross_paragraph_marks_and_escapes_html():
    from site_app.reply_visibility import visible_source

    source = ('[color=#c44536]前\n\n> [replyview]秘密甲\n>\n> 秘密乙[/replyview]\n\n后[/color]'
              '\n\n> <img src=x onerror=alert(1)> [坏](javascript:alert(1))')
    rendered = render_blocks(parse_blocks(source))
    assert rendered.count('<blockquote>') == 2
    assert rendered.count('color:#c44536') == 4
    assert '秘密甲' in rendered and '秘密乙' in rendered and '回复后可见' in rendered
    assert '[replyview]' not in rendered and '[/color]' not in rendered
    assert '<img' not in rendered and '&lt;img' in rendered and 'href="javascript:' not in rendered
    guest = render_blocks(parse_blocks(visible_source(source, False)))
    assert '秘密甲' not in guest and '秘密乙' not in guest and '回复后可见' in guest


@pytest.fixture
def blockquote_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from site_app.main import create_app

    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'blockquote.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'blockquote-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET author_id='user-b', state='published', version=1, "
                       "source_markdown='[replyview]SECRET-BLOCKQUOTE-TARGET[/replyview]' "
                       'WHERE topic_id=102 AND post_number=3')
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number>1 AND author_id='user-u'")
        yield instance


def test_blockquote_preview_publication_and_floor_permissions_match(blockquote_client):
    client = blockquote_client
    login = client.post('/api/v1/auth/login', json={
        'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    assert login.status_code == 200
    headers = {'Authorization': 'Bearer ' + login.json()['token']}
    client.cookies.clear()
    source = ('前文\r\n\r\n> 讨论问题：$x+1$ 与 \\(y^2\\) :floor[102:3:1]:\r\n'
              '> [replyview]PRIVATE-BLOCKQUOTE :floor[102:3:1]:[/replyview]\r\n\r\n后文')
    preview = client.post('/api/v1/content/preview', headers=headers, json={'sourceMarkdown': source})
    assert preview.status_code == 200
    data = preview.json()
    assert '<blockquote>' in data['html'] and data['html'].count('formula-src') == 2
    assert 'SECRET-BLOCKQUOTE-TARGET' in data['html']
    assert '/discussions/102?postNumber=3#post-3' in data['html']
    response = client.post('/api/v1/discussions/102/replies', headers=headers, json={
        'sourceMarkdown': source, 'intentId': 'blockquote-preview-publication-01'})
    assert response.status_code == 200
    number = response.json()['postNumber']
    post = next(p for p in client.get('/api/v1/discussions/102', headers=headers).json()['posts']
                if p['postNumber'] == number)
    assert post['sourceMarkdown'] == source and post['blocks'] == data['blocks']
    assert render_blocks(post['blocks']) == data['html']
    guest = next(p for p in client.get('/api/v1/discussions/102').json()['posts'] if p['postNumber'] == number)
    assert 'PRIVATE-BLOCKQUOTE' not in str(guest) and 'SECRET-BLOCKQUOTE-TARGET' not in str(guest)
    refs = [item for block in guest['blocks'] if block['type'] == 'paragraph'
            for item in block['inlines'] if item.get('floorQuote')]
    assert len(refs) == 1 and refs[0]['type'] == 'link'

    limited = client.post('/api/v1/content/preview', headers=headers,
                          json={'sourceMarkdown': '> ' + ' '.join([':floor[102:3:1]:'] * 33)}).json()
    assert limited['html'].count('SECRET-BLOCKQUOTE-TARGET') == 32
    assert '引用数量过多' in limited['html'] and '<blockquote>' in limited['html']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET version=2,source_markdown='CHANGED-BLOCKQUOTE-TARGET' "
                   'WHERE topic_id=102 AND post_number=3')
    changed = client.post('/api/v1/content/preview', headers=headers,
                          json={'sourceMarkdown': '> :floor[102:3:1]:'}).json()
    assert '原楼内容已变化' in changed['html'] and 'CHANGED-BLOCKQUOTE-TARGET' not in str(changed)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
    withdrawn = client.post('/api/v1/content/preview', headers=headers,
                            json={'sourceMarkdown': '> :floor[102:3:1]:'}).json()
    assert '引用来源已撤下或不可用' in withdrawn['html']
    assert '乔北' not in withdrawn['html'] and 'SECRET-BLOCKQUOTE-TARGET' not in str(withdrawn)
