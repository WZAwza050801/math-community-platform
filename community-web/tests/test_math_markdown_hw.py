import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.reply_visibility import visible_source
from site_app.textutil import parse_blocks, render_blocks


@pytest.mark.parametrize('source, formula', [
    ('$x+1$', 'x+1'),
    (r'中文 $E/\mathbb{Q}$ 与旧式 \(y^2\)', r'E/\mathbb{Q}'),
    ('$2x+1$', '2x+1'),
    ('$100$', '100'),
    (r'$x+\$y$', r'x+\$y'),
])
def test_single_dollar_inline_math(source, formula):
    blocks = parse_blocks(source)
    assert any(item['type'] == 'formula' and item['text'] == formula
               for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])
    assert 'class="formula-src"' in render_blocks(blocks)


@pytest.mark.parametrize('source', [
    '金额 $100', '金额 $100和$200', '金额 $100 和 $200。',
    r'转义 \$x\$ 与 \$100', '$ x$', '$x $', '未闭合 $x',
])
def test_currency_escaped_and_unmatched_dollars_stay_literal(source):
    blocks = parse_blocks(source)
    assert all(item['type'] != 'formula' for block in blocks if block['type'] == 'paragraph'
               for item in block['inlines'])
    assert '$' in render_blocks(blocks)


def test_dollar_math_cannot_pair_across_source_lines_or_block_boundaries():
    source = '$cross\nline$\n\n$paragraph\n\nbreak$\n\n$before\n\n$$z$$\n\nafter$'
    blocks = parse_blocks(source)
    assert not any(item['type'] == 'formula' for block in blocks if block['type'] == 'paragraph'
                   for item in block['inlines'])
    assert {'type': 'formula', 'display': True, 'text': 'z'} in blocks
    assert '$cross line$' in render_blocks(blocks)
    assert parse_blocks('普通\n折行') == [
        {'type': 'paragraph', 'inlines': [{'type': 'text', 'text': '普通 折行'}]}]


def test_dollars_in_urls_and_unfinished_display_delimiters_stay_literal():
    source = 'https://example.org/$path$ 和 [网址](https://example.org/$target$)\n\n$$unfinished$'
    blocks = parse_blocks(source)
    output = render_blocks(blocks)
    assert 'href="https://example.org/$path$"' in output
    assert 'href="https://example.org/$target$"' in output
    assert 'formula-src' not in output and '$$unfinished$' in output


@pytest.mark.parametrize('source, code', [
    ('金额 $100 和 $200 应保持文字；代码 `$x$` 不应变成公式。\n'
     r'故意输入不支持的命令以检查源码保留：$\HWUnknown{x}$。', '$x$'),
    ('金额 $100和$200；代码 ``$x$``；合法 $100$。', '$x$'),
    ('$before `code` after$；合法 $100$。', 'code'),
    ('$before ``$code$`` after$；合法 $100$。', '$code$'),
])
def test_dollar_math_cannot_cross_backtick_code_boundaries(source, code):
    blocks = parse_blocks(source)
    inlines = [item for block in blocks if block['type'] == 'paragraph' for item in block['inlines']]
    assert any(item['type'] == 'code' and item['text'] == code for item in inlines)
    formulas = [item['text'] for item in inlines if item['type'] == 'formula']
    expected = [r'\HWUnknown{x}'] if 'HWUnknown' in source else ['100']
    assert formulas == expected
    output = render_blocks(blocks)
    assert '<code>' + code + '</code>' in output
    if '金额' in source:
        assert '$100' in output and '$200' in output


def test_preview_preserves_currency_and_code_before_unknown_math_command(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'math-hw-code-boundary.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'synthetic-math-hw-code-boundary')
    source = ('金额 $100 和 $200 应保持文字；代码 `$x$` 不应变成公式。\n'
              r'故意输入不支持的命令以检查源码保留：$\HWUnknown{x}$。')
    with TestClient(create_app()) as client:
        response = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert response.status_code == 200
    output = response.json()['html']
    assert '金额 $100 和 $200 应保持文字；代码 <code>$x$</code> 不应变成公式。' in output
    assert output.count('class="formula-src"') == 1
    assert r'<code class="formula-src">\HWUnknown{x}</code>' in output


def test_dollar_math_respects_code_display_blocks_and_legacy_delimiters():
    source = '`$code$` 和 $x$、\\(y\\)\n\n$$z^2$$\n\n```md\n## code $q$\n```'
    blocks = parse_blocks(source)
    output = render_blocks(blocks)
    assert '<code>$code$</code>' in output and '<pre' in output and '## code $q$' in output
    assert [item['text'] for block in blocks if block['type'] == 'paragraph'
            for item in block['inlines'] if item['type'] == 'formula'] == ['x', 'y']
    assert {'type': 'formula', 'display': True, 'text': 'z^2'} in blocks


@pytest.mark.parametrize('level', range(1, 7))
def test_top_level_atx_heading_interrupts_prose_and_keeps_inline_features(level):
    source = '前文\n' + '#' * level + ' **结论** $x$ :floor[102:3:1]: ###\n后文'
    blocks = parse_blocks(source)
    assert [block.get('heading') for block in blocks] == [None, level, None]
    assert all(block['type'] == 'paragraph' for block in blocks)
    output = render_blocks(blocks)
    assert output.startswith('<p>前文</p><h' + str(level) + '>')
    assert '<strong>结论</strong>' in output and 'class="formula-src">x' in output
    assert output.endswith('</h' + str(level) + '><p>后文</p>')
    assert blocks[1]['inlines'][-1]['floorQuote']['postNumber'] == 3


def test_atx_rules_empty_heading_indentation_and_literal_nonheadings():
    blocks = parse_blocks('   ## 题目 ##\n#\n\n##无空格\n####### 太多\n\\## 转义\n\n下划线标题\n---')
    assert [block.get('heading') for block in blocks if 'heading' in block] == [2, 1]
    output = render_blocks(blocks)
    assert '<h2>题目</h2><h1></h1>' in output
    assert '##无空格' in output and '####### 太多' in output and '## 转义' in output
    assert '下划线标题' in output and '<h2>下划线标题' not in output


def test_heading_does_not_consume_code_formula_list_or_table_content():
    source = ('## 标题\n\n- $a$\n- `## 列表代码`\n\n'
              '| ## 表头 | 值 |\n|---|---|\n| $b$ | ## 单元格 |\n\n'
              '    ## 缩进代码 $c$\n\n$$\n## 数学源码\n$$\n\n'
              '\\(a\n## 旧公式内部\nb\\)\n\n`跨行\n## 行内代码`')
    blocks = parse_blocks(source)
    output = render_blocks(blocks)
    assert output.count('<h2>') == 1
    assert '<ul>' in output and '<table>' in output
    assert '## 表头' in output and '## 单元格' in output
    assert '## 缩进代码 $c$' in output and '## 数学源码' in output
    assert '## 旧公式内部' in output and '## 行内代码' in output
    assert output.count('class="formula-src"') == 4


def test_headings_and_math_keep_outer_styles_and_reply_redaction():
    source = ('[color=#c44536][align=center]\n\n## 公开 $x$\n\n[replyview]\n\n'
              '### SECRET-HW $s$\n\n[/replyview]\n\n收尾[/align][/color]')
    author = render_blocks(parse_blocks(source))
    guest = render_blocks(parse_blocks(visible_source(source, False)))
    assert '<h2>' in author and '<h3>' in author and 'SECRET-HW' in author
    assert 'color:#c44536' in author and 'editor-align-center' in author and 'reply-visible' in author
    assert '<h2>' in guest and 'SECRET-HW' not in guest and '回复后可见' in guest


def test_heading_and_formula_html_is_escaped_and_heading_metadata_is_bounded():
    output = render_blocks(parse_blocks('## <script>alert(1)</script> $<img>$'))
    assert '<h2>' in output and '&lt;script&gt;' in output and '&lt;img&gt;' in output
    assert '<script>' not in output and '<img>' not in output
    for level in (0, 7, True, '2 onclick="bad"'):
        assert render_blocks([{'type': 'paragraph', 'heading': level,
                               'inlines': [{'type': 'text', 'text': '安全'}]}]) == '<p>安全</p>'


def test_preview_publication_source_api_quote_and_locked_reader_match(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'math-hw.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'synthetic-math-hw-secret')
    source = ('## 合成结论 $E/\\mathbb{Q}$\n正文 :floor[102:3:1]:\n\n'
              '[replyview]\n\n### HW-PRIVATE $s$\n\n[/replyview]')
    with TestClient(create_app()) as client:
        preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
        assert preview.status_code == 200
        assert '<h2>' in preview.json()['html'] and 'formula-src' in preview.json()['html']
        login = client.post('/api/v1/auth/login', json={
            'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()
        headers = {'Authorization': 'Bearer ' + login['token']}
        reply = client.post('/api/v1/discussions/102/replies', headers=headers, json={
            'sourceMarkdown': source, 'intentId': 'synthetic-math-hw-publication'})
        assert reply.status_code == 200, reply.text
        number = reply.json()['postNumber']
        own = next(post for post in client.get('/api/v1/discussions/102', headers=headers).json()['posts']
                   if post['postNumber'] == number)
        assert own['sourceMarkdown'] == source and own['blocks'] == preview.json()['blocks']
        assert render_blocks(own['blocks']) == preview.json()['html']
        assert all(block['type'] in {'paragraph', 'code', 'formula'} for block in own['blocks'])
        assert any(item.get('floorQuote', {}).get('postNumber') == 3
                   for block in own['blocks'] if block['type'] == 'paragraph' for item in block['inlines'])
        client.cookies.clear()
        guest = client.get('/api/v1/discussions/102').json()
        assert 'HW-PRIVATE' not in str(guest)
        assert 'HW-PRIVATE' not in client.get('/discussions/102').text
        reader = client.post('/api/v1/auth/login', json={
            'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}).json()
        reader_headers = {'Authorization': 'Bearer ' + reader['token']}
        assert 'HW-PRIVATE' not in client.get(f'/discussions/102/reply?postNumber={number}', headers=reader_headers).text
        with sqlite3.connect(client.app.state.settings.db_path) as db:
            assert db.execute('SELECT source_markdown FROM posts WHERE topic_id=102 AND post_number=?',
                              (number,)).fetchone()[0] == source
