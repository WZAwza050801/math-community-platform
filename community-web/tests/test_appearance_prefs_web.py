import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'appearance-prefs.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'appearance-prefs-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def test_preference_assets_are_client_only_and_loaded_everywhere(client):
    home = client.get('/')
    assert home.status_code == 200
    assert '/static/appearance-prefs.js?v=l189-w814' in home.text
    assert '/static/appearance-prefs.css?v=l189-w814' in home.text
    # 服务端不写任何个人化属性或隐藏模块，偏好全部由浏览器根据本地存储决定
    assert 'data-density=' not in home.text
    assert 'data-skin=' not in home.text
    for module in ('stats', 'features', 'hot'):
        assert f' data-home-module="{module}" hidden' not in home.text


def test_homepage_modules_are_marked_for_optional_hiding(client):
    home = client.get('/')
    for module in ('stats', 'hot'):
        assert f'data-home-module="{module}"' in home.text, module
    # 推荐阅读可能为空；出现时必须带挂钩标记
    if '推荐阅读' in home.text:
        assert 'data-home-module="features"' in home.text
    # 未启用脚本时模块照常显示，标记只是为脚本提供挂钩
    assert 'data-home-module="hot">' in home.text


def test_account_exposes_disabled_preference_controls(client):
    assert client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/account')
    assert page.status_code == 200
    assert 'data-appearance-density disabled' in page.text
    assert 'data-appearance-skin disabled' in page.text
    assert page.text.count('data-appearance-home-module disabled') == 3
    assert 'data-appearance-prefs-status' in page.text
    assert '不改字号、行高、系统对比度与动效设置' in page.text
    # 既有外观与隐私控件保持原样
    assert 'data-appearance-mode disabled' in page.text and 'data-appearance-privacy disabled' in page.text


def test_preference_static_assets_are_local_and_small(client):
    script = client.get('/static/appearance-prefs.js')
    assert script.status_code == 200
    assert 'javascript' in script.headers['content-type']
    assert 'comfortable' in script.text and 'spacious' in script.text
    style = client.get('/static/appearance-prefs.css')
    assert style.status_code == 200
    assert 'text/css' in style.headers['content-type']
    assert 'data-density="compact"' in style.text
    assert 'prefers-contrast: more' in style.text


def test_home_scenes_keep_semantic_content_and_no_script_fallback(client):
    home = client.get('/')
    assert home.status_code == 200
    assert 'data-home-scenes' in home.text
    assert 'data-home-scene-canvas aria-hidden="true"' in home.text
    assert 'data-home-scenes aria-labelledby="home-hero-title"' in home.text
    assert '<h1 id="home-hero-title">Mathesis 数学研究平台</h1>' in home.text
    assert 'href="/problems"' in home.text and 'href="/communities"' in home.text
    assert 'data-home-scene disabled' in home.text
    assert 'data-home-scene-mode disabled' in home.text
    assert '启用浏览器脚本后可选择场景' in home.text
    for scene in ('fluid', 'aurora', 'contours', 'flow', 'kaleido', 'lorenz', 'koch', 'galaxy'):
        assert f'value="{scene}"' in home.text
    # 原有真实内容区域不得被场景首层替换。
    for text in ('数学新闻', '十大热帖', '登录', '注册'):
        assert text in home.text


def test_home_scene_assets_are_local_and_only_loaded_on_homepage(client):
    home = client.get('/')
    assert '<link rel="stylesheet" href="/static/home-scenes.css">' in home.text
    assert '<script defer src="/static/home-scenes.js"></script>' in home.text
    for path in ('/news', '/problems', '/discussions?sort=new', '/account'):
        page = client.get(path)
        assert page.status_code == 200
        assert '/static/home-scenes.js' not in page.text
        assert '/static/home-scenes.css' not in page.text
        assert 'data-home-scene-canvas' not in page.text
    script = client.get('/static/home-scenes.js')
    assert script.status_code == 200
    assert 'http://' not in script.text and 'https://' not in script.text
    style = client.get('/static/home-scenes.css')
    assert style.status_code == 200
    assert '@media (prefers-reduced-motion: reduce)' in style.text
