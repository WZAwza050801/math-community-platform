"""L189 W8-10：通知提醒只含计数、逐项授权、可关闭、不泄露受限正文。"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'site_app' / 'static'

FORBIDDEN_IN_SCRIPT = ['topicTitle', 'postExcerpt', 'sourceMarkdown', 'item.body']


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'push.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-push-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303


def test_notifications_page_offers_three_separate_opt_ins(client):
    login(client)
    page = client.get('/account/notifications')
    assert page.status_code == 200
    for field in ('title', 'badge', 'desktop'):
        assert f'data-push-toggle="{field}"' in page.text, field
    # 默认全部未勾选：逐项授权，不能预先打开。
    for field in ('title', 'badge', 'desktop'):
        pattern = rf'<input type="checkbox" data-push-toggle="{field}"[^>]*>'
        match = re.search(pattern, page.text)
        assert match and 'checked' not in match.group(0), field


def test_notifications_page_ships_the_push_controller(client):
    login(client)
    page = client.get('/account/notifications')
    assert '/static/notification-push.js?v=l189-w810' in page.text
    assert '/static/notification-push.css?v=l189-w810' in page.text
    assert client.get('/static/notification-push.js').status_code == 200
    assert client.get('/static/notification-push.css').status_code == 200


def test_anonymous_visitors_do_not_get_the_push_controller(client):
    page = client.get('/login')
    assert page.status_code == 200
    assert 'notification-push.js' not in page.text


def test_controller_never_reads_notification_bodies():
    script = (STATIC / 'notification-push.js').read_text(encoding='utf-8')
    for forbidden in FORBIDDEN_IN_SCRIPT:
        assert forbidden not in script, forbidden
    # 只打计数接口；summary 不返回标题或摘要。
    assert script.count("fetch('/api/v1/me/notifications/summary'") == 1
    assert "'你有 ' + count + ' 条未读通知" in script


def test_settings_explain_scope_and_persistence():
    template = (ROOT / 'site_app' / 'templates' / 'notifications.html').read_text(encoding='utf-8')
    assert '只包含未读条数' in template
    assert '不包含主题标题' in template
    assert '偏好不写账号' in template


def test_push_status_region_is_live_and_empty_by_default(client):
    login(client)
    page = client.get('/account/notifications')
    assert 'data-push-status role="status"' in page.text


def test_notification_push_node_harness_passes():
    if shutil.which('node') is None:
        pytest.skip('node 不在 PATH 中')
    result = subprocess.run(['node', str(ROOT / 'tests' / 'notification_push.test.mjs')],
                            capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'notification push: 9 passed' in result.stdout


def test_layout_has_no_horizontal_overflow_markers():
    css = (STATIC / 'notification-push.css').read_text(encoding='utf-8')
    assert 'max-width: 480px' in css
    assert 'overflow-x' not in css  # 不用裁剪掩盖溢出
