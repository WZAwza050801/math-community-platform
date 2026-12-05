"""L189 W8-07：外站媒体默认只给链接、同意后才播、素材逐文件留许可、不可用有无障碍替代。"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.emoji import EMOJI, EMOJI_CREDIT, EMOJI_LICENSE
from site_app.main import create_app
from site_app.textutil import parse_blocks, render_blocks

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'site_app' / 'static'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'media.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-media-secret')
    with TestClient(create_app()) as instance:
        yield instance


def html(source):
    return render_blocks(parse_blocks(source))


def test_every_emoji_asset_registers_license_source_and_author():
    assert len(EMOJI) == 18
    for item in EMOJI.values():
        assert item['license'] in {'CC0-1.0', 'CC-BY-4.0'}, item['id']
        assert item['source'].strip() and item['author'].strip(), item['id']
        assert (STATIC / 'emoji' / item['file']).is_file(), item['file']
    assert EMOJI_LICENSE == 'CC0-1.0'
    assert 'CC0' in EMOJI_CREDIT


def test_emoji_manifest_is_served_with_license_metadata(client):
    response = client.get('/static/emoji/manifest.json')
    assert response.status_code == 200
    data = response.json()
    assert data['license'] == 'CC0-1.0'
    assert data['licenseUrl'].startswith('https://creativecommons.org/')
    for group in data['groups']:
        for item in group['items']:
            assert item['license'] and item['source'] and item['author']


@pytest.mark.parametrize('kind,ext', [('video', 'mp4'), ('audio', 'mp3')])
def test_external_av_is_linked_first_and_never_eager(kind, ext):
    output = html(f'[{kind}]https://example.org/media.{ext}[/{kind}]')
    assert f'<{kind}' not in output
    assert 'controls' not in output and 'preload=' not in output and 'autoplay' not in output
    assert f'data-load-media="{kind}"' in output
    assert 'class="external-media-link"' in output and 'rel="noopener noreferrer external"' in output
    assert '<noscript>' in output
    # 同意加载按钮在链接之前，键盘可先到达。
    assert output.index('data-load-media') < output.index('external-media-link')


def test_bili_is_gated_with_official_link_and_status_region():
    output = html('[bili]BV1bU4y1c7it?p=2[/bili]')
    assert '<iframe' not in output
    assert 'autoplay=0' in output
    assert 'autoplay=1' not in output
    assert 'aria-label="同意加载 B 站播放器并播放' in output
    assert 'rel="noopener noreferrer external"' in output
    assert 'role="status"' in output
    assert '<noscript>' in output


def test_media_without_js_still_has_a_readable_alternative():
    output = html('[video]https://example.org/v.mp4[/video]')
    # 无脚本时：按钮不可用，但 noscript 说明 + 直接链接仍在。
    assert '<noscript>' in output and '未启用脚本时不会在页内播放' in output
    assert 'href="https://example.org/v.mp4"' in output


def test_unavailable_emoji_image_falls_back_to_readable_text():
    script = (STATIC / 'editor-emoji.js').read_text(encoding='utf-8')
    assert "image.addEventListener('error'" in script
    assert 'emoji-fallback' in script
    # 渲染层始终带 alt，图片坏掉时浏览器显示替代文字。
    output = html(':emoji[compass-cat-wave]:')
    assert 'alt="圆规猫挥手打招呼"' in output


def test_base_template_serves_the_consent_handler(client):
    page = client.get('/help')
    assert page.status_code == 200
    assert '/static/editor-media.js?v=l189-w807' in page.text


def test_media_consent_node_harness_passes():
    if shutil.which('node') is None:
        pytest.skip('node 不在 PATH 中')
    result = subprocess.run(['node', str(ROOT / 'tests' / 'media_consent.test.mjs')],
                            capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'media consent: 7 passed' in result.stdout
