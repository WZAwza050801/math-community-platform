import pytest

from site_app.textutil import parse_blocks, render_blocks


def html(source):
    return render_blocks(parse_blocks(source))


def test_external_image_uses_markdown_and_preserves_a_link_for_old_clients():
    blocks = parse_blocks('图 ![推导图](https://example.org/figure.png) 后文')
    image = blocks[0]['inlines'][1]
    assert image['type'] == 'link' and image['href'] == 'https://example.org/figure.png'
    assert image['text'] == '推导图' and image['media'] == 'image'
    output = render_blocks(blocks)
    assert '<img ' in output and 'alt="推导图"' in output and 'loading="lazy"' in output


def test_linked_image_preserves_both_image_and_destination():
    output = html('[![图](https://example.org/a.png)](https://example.org/page)')
    assert output.count('<a ') == 1
    assert 'href="https://example.org/page"' in output
    assert 'src="https://example.org/a.png"' in output


@pytest.mark.parametrize('kind', ['video', 'audio'])
def test_media_has_controls_and_a_fallback_link(kind):
    source = f'[{kind}]https://example.org/sample.{"mp4" if kind == "video" else "mp3"}[/{kind}]'
    output = html(source)
    assert f'<{kind} ' in output and ' controls' in output and 'preload="none"' in output
    assert '<a href="https://example.org/' in output


@pytest.mark.parametrize(('reference', 'argument', 'part'), [
    ('BV1bU4y1c7it', 'bvid=BV1bU4y1c7it', 1),
    ('av675829674?p=3', 'aid=675829674', 3),
    ('https://www.bilibili.com/video/BV1bU4y1c7it?p=2', 'bvid=BV1bU4y1c7it', 2),
])
def test_bili_retains_part_and_official_link(reference, argument, part):
    blocks = parse_blocks(f'[bili]{reference}[/bili]')
    item = blocks[0]['inlines'][0]
    assert item['type'] == 'link' and item['media'] == 'bili'
    output = render_blocks(blocks)
    assert 'data-bili-player=' in output and argument in output and f'page={part}' in output
    assert f'p={part}' in item['href'] and item['href'].startswith('https://www.bilibili.com/video/')


@pytest.mark.parametrize('source', [
    '[video]javascript:alert(1)[/video]',
    '[audio]https://user:pass@example.org/a.mp3[/audio]',
    '[bili]https://bilibili.com.evil.example/video/BV1bU4y1c7it[/bili]',
    '[bili]BV1bU4y1c7it?p=0[/bili]',
    '![坏图](javascript:alert(1))',
    '`[video]https://example.org/movie.mp4[/video]`',
])
def test_invalid_or_code_media_remain_non_executable(source):
    output = html(source)
    assert '<video' not in output and '<audio' not in output and '<img ' not in output
    assert 'data-bili-player' not in output and '<iframe' not in output


def test_media_and_normal_markdown_link_mix():
    output = html('**观看** [仓库](https://github.com/example/repo) [video]https://example.org/a.mp4[/video]')
    assert '<strong>观看</strong>' in output and 'href="https://github.com/example/repo"' in output
    assert '<video ' in output
