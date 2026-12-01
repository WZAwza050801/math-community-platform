from site_app.textutil import parse_blocks, render_blocks


def test_table_renders_math_and_links_with_readable_legacy_paragraphs():
    source = ('前文\n\n| 项目 | 推导 |\n| :--- | ---: |\n'
              '| [仓库](https://github.com/example/repo) | \\(x+1\\) |\n'
              '| `a\\|b` | **重点** |\n\n后文')
    blocks = parse_blocks(source)
    rendered = render_blocks(blocks)
    assert '<table' in rendered and '<th' in rendered and '<td' in rendered
    assert 'href="https://github.com/example/repo"' in rendered
    assert 'formula-src">x+1' in rendered and '<code>a|b</code>' in rendered
    assert '<strong>重点</strong>' in rendered
    assert all(block['type'] in {'paragraph', 'formula', 'code'} for block in blocks)
    assert all(item['type'] in {'text', 'code', 'link', 'formula'}
               for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])
    assert any(' | ' in ''.join(item['text'] for item in block['inlines'])
               for block in blocks if block['type'] == 'paragraph')


def test_table_preserves_surrounding_formatting_and_empty_cells():
    source = '[color=#c44536]前文\n\n| 项 | 值 |\n| --- | --- |\n| 空 | |\n\n后文[/color]'
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert '<table' in html and '<td></td>' in html
    assert html.count('color:#c44536') >= 3
    assert '[color=' not in html and '[/color]' not in html


def test_table_syntax_inside_code_and_block_formula_is_not_a_table():
    source = '```tex\n| a | b |\n|---|---|\n```\n\n$$\n| x | y |\n|---|---|\n$$'
    blocks = parse_blocks(source)
    assert [block['type'] for block in blocks] == ['code', 'formula']
    assert '<table' not in render_blocks(blocks)


def test_windows_newlines_code_money_and_emoji_inside_table():
    source = ('| 代码 | 金额 | 表情 |\r\n|---|---|---|\r\n'
              '| `$$x$$` | $100 | :emoji[compass-cat-wave]: |')
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert '<table' in html and '<code>$$x$$</code>' in html and '$100' in html
    assert 'community-emoji' in html and 'formula-src' not in html


def test_table_cells_keep_html_and_unsafe_links_non_executable():
    html = render_blocks(parse_blocks('| 标题 | 说明 |\n|---|---|\n| <img src=x> | [坏](javascript:alert(1)) |'))
    assert '<table' in html and '<img' not in html and '&lt;img' in html
    assert 'href="javascript:' not in html


def test_table_keeps_surrounding_code_formula_and_literal_pipe():
    source = ('公式 $$x^2$$\n\n| A | B |\n|---|---|\n| \\(z\\) | `a\\|b` |\n\n'
              '```tex\n| not | table |\n|---|---|\n```')
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert sum(block['type'] == 'formula' for block in blocks) == 1
    assert sum(block['type'] == 'code' for block in blocks) == 1
    assert html.count('<table') == 1 and '<code>a|b</code>' in html


def test_display_formula_immediately_after_table_is_not_swallowed():
    source = '| 项 | 值 |\n|---|---|\n| a | b |\n$$\nx^2 + 1\n$$'
    blocks = parse_blocks(source)
    assert sum(bool(block.get('table')) for block in blocks) == 2
    assert any(block['type'] == 'formula' and block['text'] == 'x^2 + 1' for block in blocks)


def test_adjacent_tables_have_independent_headers():
    source = '| 第一 | 第二 |\n|---|---|\n| a | b |\n\n| 甲 | 乙 |\n|---|---|\n| c | d |'
    html = render_blocks(parse_blocks(source))
    assert html.count('<table') == 2 and html.count('<thead>') == 2 and html.count('<tbody>') == 2


def test_entire_restricted_table_has_one_readable_label():
    source = '[replyview]\n\n| 项 | 值 |\n|---|---|\n| 私密 | 内容 |\n\n[/replyview]'
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert html.count('回复后可见：') == 1
    assert all('replyview' in item.get('marks', []) for block in blocks if block.get('table')
               for item in block['inlines'] if not item.get('tableSeparator') and item['text'])


def test_oversized_table_falls_back_to_readable_source_without_losing_rows():
    source = '| A | B |\n|---|---|\n' + '| 甲 | 尾标记 |\n' * 5000
    blocks = parse_blocks(source)
    text = ''.join(item['text'] for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])
    assert text.count('尾标记') == 5000


def test_extra_table_cells_are_never_silently_discarded():
    source = '| 项 | 值 |\n|---|---|\n| 甲 | 乙 | 不应消失 |\n'
    blocks = parse_blocks(source)
    html = render_blocks(blocks)
    assert '不应消失' in html
    assert '<table' not in html
    assert any('不应消失' in item['text'] for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])


def test_escaped_pipes_are_not_treated_as_extra_cells():
    source = '| 项 | 值 |\n|---|---|\n| a\\|b | `c\\|d` |\n'
    html = render_blocks(parse_blocks(source))
    assert '<table' in html and 'a|b' in html and '<code>c|d</code>' in html
