from pathlib import Path

from PIL import Image

from site_app.emoji import EMOJI
from site_app.textutil import parse_blocks, render_blocks


def test_known_emoji_renders_with_stable_id_and_accessible_text():
    source = '前文 :emoji[compass-cat-wave]: 后文'
    blocks = parse_blocks(source)
    emoji = next(item for item in blocks[0]['inlines'] if item.get('emojiId'))
    assert emoji['type'] == 'text' and emoji['emojiId'] == 'compass-cat-wave'
    assert '圆规猫' in emoji['text']
    html = render_blocks(blocks)
    assert 'src="/static/emoji/compass-cat-wave.png"' in html
    assert 'alt="圆规猫挥手打招呼"' in html


def test_unknown_or_code_emoji_remains_readable_and_does_not_inject_html():
    source = ':emoji[unknown-id]: `:emoji[compass-cat-wave]:` :emoji[../../bad]:'
    html = render_blocks(parse_blocks(source))
    assert ':emoji[unknown-id]:' in html and ':emoji[../../bad]:' in html
    assert '<code>:emoji[compass-cat-wave]:</code>' in html
    assert '<img' not in html


def test_emoji_syntax_in_bare_url_remains_part_of_the_address():
    marker = ':emoji[compass-cat-wave]:'
    address = 'https://example.org/path/' + marker
    blocks = parse_blocks(address + '，再见 ' + marker)
    items = blocks[0]['inlines']
    assert items[0]['type'] == 'link' and items[0]['text'] == address
    assert '%5Bcompass-cat-wave%5D' in items[0]['href']
    assert sum(item.get('emojiId') == 'compass-cat-wave' for item in items) == 1
    assert render_blocks(blocks).count('class="community-emoji"') == 1


def test_link_label_code_and_formula_emoji_boundaries():
    marker = ':emoji[compass-cat-wave]:'
    source = f'[链接 {marker}](https://example.org) `{marker}` \\(\\text{{{marker}}}\\)'
    items = parse_blocks(source)[0]['inlines']
    assert sum(item.get('emojiId') == 'compass-cat-wave' for item in items) == 1
    assert any(item['type'] == 'link' and item['href'] == 'https://example.org' for item in items)
    assert any(item['type'] == 'code' and item['text'] == marker for item in items)
    assert any(item['type'] == 'formula' and marker in item['text'] for item in items)


def test_emoji_after_parenthesized_url_is_not_part_of_the_url():
    marker = ':emoji[compass-cat-wave]:'
    items = parse_blocks('(https://example.org)' + marker)[0]['inlines']
    assert any(item['type'] == 'link' and item['text'] == 'https://example.org' for item in items)
    assert sum(item.get('emojiId') == 'compass-cat-wave' for item in items) == 1


def test_many_urls_inside_inline_code_do_not_break_a_following_url():
    marker = ':emoji[compass-cat-wave]:'
    address = 'https://example.org/path/' + marker
    source = '`' + ('https://example.org/code ' * 257) + '` ' + address
    items = parse_blocks(source)[0]['inlines']
    assert any(item['type'] == 'link' and item['text'] == address for item in items)
    assert not any('emojiId' in item for item in items)


def test_only_standalone_stickers_use_large_layout():
    marker = ':emoji[compass-cat-wave]:'
    for message in (marker, marker+' '+marker):
        assert 'class="emoji-line"' in render_blocks(parse_blocks(message))
    for message in ('你好 '+marker, marker+' 你好', marker+' `code`', '普通段落'):
        assert 'emoji-line' not in render_blocks(parse_blocks(message))


def test_eighteen_assets_have_transparency_and_clear_margin():
    assert len(EMOJI) == 18
    directory = Path(__file__).resolve().parents[1] / 'site_app' / 'static' / 'emoji'
    for item in EMOJI.values():
        with Image.open(directory / item['file']) as image:
            assert image.size == (192, 192) and image.mode == 'RGBA'
            alpha = image.getchannel('A')
            assert alpha.getpixel((0, 0)) == 0
            left, top, right, bottom = alpha.getbbox()
            assert left >= 8 and top >= 8 and right <= 184 and bottom <= 184
