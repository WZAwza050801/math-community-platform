import pytest

from site_app.textutil import parse_blocks, render_blocks


@pytest.mark.parametrize('source', [
    '前文\r\n\r\n```tex\r\n$$x$$\r\n\\(y\\)\r\n```\r\n\r\n后文',
    '前文\n\n```c++\n$$x$$\n\\(y\\)\n```\n\n后文',
    '前文\n\n~~~tex\n$$x$$\n\\(y\\)\n~~~\n\n后文',
    '前文\n\n````tex\n```\n$$x$$\n\\(y\\)\n```\n````\n\n后文',
])
def test_fenced_code_keeps_math_delimiters_literal(source):
    blocks = parse_blocks(source)
    code = [block for block in blocks if block['type'] == 'code']
    assert len(code) == 1
    assert '$$x$$' in code[0]['text'] and r'\(y\)' in code[0]['text']
    assert not any(block['type'] == 'formula' for block in blocks)
    html = render_blocks(blocks)
    assert '$$x$$' in html and 'formula-src' not in html


def test_multiple_backtick_inline_code_keeps_math_literal():
    blocks = parse_blocks('前文 ``代码 ` $$x$$ ` 代码`` 后文')
    assert [item['type'] for item in blocks[0]['inlines']] == ['text', 'code', 'text']
    assert '$$x$$' in blocks[0]['inlines'][1]['text']
    assert 'formula-src' not in render_blocks(blocks)


def test_unclosed_or_shorter_fence_keeps_following_math_in_code():
    source = '````tex\n首行\n```\n$$x$$\n\\(y\\)'
    blocks = parse_blocks(source)
    assert blocks == [{'type': 'code', 'text': '首行\n```\n$$x$$\n\\(y\\)'}]


def test_code_fence_and_real_formula_are_distinct_after_windows_newlines():
    source = '~~~tex\r\n$$literal$$\r\n~~~\r\n\r\n$$actual$$'
    blocks = parse_blocks(source)
    assert [block['type'] for block in blocks] == ['code', 'formula']
    assert blocks[0]['text'] == '$$literal$$' and blocks[1]['text'] == 'actual'


def test_code_fence_survives_existing_formatting_across_blocks():
    source = '[size=24]前文\n\n~~~c++\n$$literal$$\n~~~\n\n后文[/size]'
    blocks = parse_blocks(source)
    assert [block['type'] for block in blocks] == ['paragraph', 'code', 'paragraph']
    assert blocks[1]['text'] == '$$literal$$' and blocks[1]['marks'] == ['size:24']


def test_unclosed_inline_code_cannot_consume_following_fence():
    source = '未闭合的 ` 标记\n```tex\n`变量` $$literal$$\n```'
    blocks = parse_blocks(source)
    assert any(block['type'] == 'code' and block['text'] == '`变量` $$literal$$' for block in blocks)
    assert not any(block['type'] == 'formula' for block in blocks)


def test_fence_preserves_meaningful_empty_lines():
    blocks = parse_blocks('```tex\n\n$$x$$\n\n\n```')
    assert blocks == [{'type': 'code', 'text': '\n$$x$$\n\n'}]


@pytest.mark.parametrize('indent', ['    ', '\t'])
@pytest.mark.parametrize('prefix', ['', '前文\n\n'])
def test_indented_code_preserves_math_tokens_at_document_start_and_after_prose(indent, prefix):
    source = prefix + indent + '$$literal$$\n' + indent + r'print("\(x\)")' + '\n\n$$actual$$'
    blocks = parse_blocks(source)
    code = [block for block in blocks if block['type'] == 'code']
    formulas = [block for block in blocks if block['type'] == 'formula']
    assert len(code) == 1 and code[0]['text'] == '$$literal$$\n' + r'print("\(x\)")'
    assert [block['text'] for block in formulas] == ['actual']
    assert r'\(x\)' in render_blocks(blocks)


def test_indented_code_does_not_interrupt_a_paragraph():
    blocks = parse_blocks('段落继续\n    公式 \\(x\\)')
    assert not any(block['type'] == 'code' for block in blocks)
    assert any(item['type'] == 'formula' and item['text'] == 'x'
               for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])


def test_indentation_inside_display_formula_is_still_formula():
    blocks = parse_blocks('$$\n\n    x + y\n\n$$')
    assert len(blocks) == 1 and blocks[0]['type'] == 'formula'
    assert 'x + y' in blocks[0]['text']


def test_indented_code_with_unmatched_dollars_does_not_consume_following_formula():
    blocks = parse_blocks('    print("$$")\n\n$$real$$\n\n    print("\\(y\\)")')
    assert [block['type'] for block in blocks] == ['code', 'formula', 'code']
    assert blocks[0]['text'] == 'print("$$")' and blocks[1]['text'] == 'real'
    assert blocks[2]['text'] == 'print("\\(y\\)")'


def test_indented_code_escapes_html_and_keeps_blank_lines():
    blocks = parse_blocks('    <script>$$x$$</script>\n\n    line two')
    assert blocks == [{'type': 'code', 'text': '<script>$$x$$</script>\n\nline two'}]
    html = render_blocks(blocks)
    assert '<script>' not in html and '&lt;script&gt;' in html


@pytest.mark.parametrize('source', [
    '- 推导步骤\n\n        $$literal$$\n        \\(x\\)',
    '>     $$literal$$\n>     \\(x\\)',
    '-     $$literal$$\n      \\(x\\)',
])
def test_indented_code_in_list_or_blockquote_keeps_math_literal(source):
    blocks = parse_blocks(source)
    code = [block for block in blocks if block['type'] == 'code']
    assert len(code) == 1 and '$$literal$$' in code[0]['text'] and r'\(x\)' in code[0]['text']
    assert not any(block['type'] == 'formula' for block in blocks)
    assert not any(item['type'] == 'formula' for block in blocks if block['type'] == 'paragraph' for item in block['inlines'])


@pytest.mark.parametrize('source', [
    '> ```tex\n> $$literal$$\n> \\(x\\)\n> ```',
    '- ```tex\n  $$literal$$\n  \\(x\\)\n  ```',
    '> ~~~tex\n> $$literal$$\n> \\(x\\)\n> ~~~',
])
def test_nested_fenced_code_preserves_contents_without_container_markers(source):
    blocks = parse_blocks(source)
    code = [block for block in blocks if block['type'] == 'code']
    assert len(code) == 1 and code[0]['text'] == '$$literal$$\n' + r'\(x\)'
    assert not any(block['type'] == 'formula' for block in blocks)


def test_many_indented_blocks_keep_all_text_before_a_later_formula():
    source = ('    code\n\nplain text\n\n' * 500) + '$$actual$$'
    blocks = parse_blocks(source)
    assert sum(block['type'] == 'code' and block['text'] == 'code' for block in blocks) == 500
    assert sum(block['type'] == 'paragraph' for block in blocks) == 500
    assert blocks[-1]['type'] == 'formula' and blocks[-1]['text'] == 'actual'


@pytest.mark.parametrize('separator', ['\u2028', '\u2029', '\u0085'])
def test_unicode_separators_do_not_shift_code_offsets(separator):
    source = 'before' + separator + 'more\n\n    $$literal$$\n\nafter'
    blocks = parse_blocks(source)
    assert [block['type'] for block in blocks] == ['paragraph', 'code', 'paragraph']
    assert blocks[0]['inlines'][0]['text'] == 'before' + separator + 'more'
    assert blocks[1]['text'] == '$$literal$$'
    assert blocks[2]['inlines'][0]['text'] == 'after'
