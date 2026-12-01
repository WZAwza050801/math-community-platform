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
