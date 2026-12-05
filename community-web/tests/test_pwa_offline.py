"""L189 W8-09：PWA 离线缓存的服务器侧契约。"""

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'pwa.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-pwa-secret')
    with TestClient(create_app()) as instance:
        yield instance


def test_manifest_is_served_with_pwa_fields(client):
    response = client.get('/manifest.webmanifest')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('application/manifest+json')
    assert response.headers['cache-control'] == 'public, max-age=300'
    data = response.json()
    assert data['start_url'] == '/'
    assert data['scope'] == '/'
    assert data['display'] == 'standalone'
    assert data['icons'] and data['icons'][0]['src'] == '/static/app-icon.svg'


def test_service_worker_is_root_scoped_and_not_cached(client):
    response = client.get('/sw.js')
    assert response.status_code == 200
    assert 'javascript' in response.headers['content-type']
    assert response.headers['service-worker-allowed'] == '/'
    assert response.headers['cache-control'] == 'no-cache'
    body = response.text
    assert 'PUBLIC_CACHE' in body
    assert 'offline_write_blocked' in body


def test_public_page_without_login_allows_worker_caching_only(client):
    page = client.get('/communities/number-theory')
    assert page.status_code == 200
    # 匿名公开页给 no-cache：HTTP 缓存每次回源核对，是否写入离线缓存完全由
    # Service Worker 的显式白名单决定。
    assert page.headers['cache-control'] == 'no-cache'
    assert 'data-private-identity' not in page.text


def test_logged_in_html_is_never_offline_cacheable(client):
    client.post('/api/v1/auth/login', json={'email': 's1@campus.example', 'password': 'fixture-password'})
    for path in ['/', '/communities/number-theory', '/discussions/102']:
        page = client.get(path)
        assert page.status_code == 200
        assert page.headers['cache-control'] == 'private, no-store'
        assert 'data-private-identity' in page.text


def test_static_and_offline_shell_are_reachable(client):
    for path in ['/static/offline.html', '/static/sw.js', '/static/app-icon.svg',
                 '/static/pwa-register.js', '/static/offline-indicator.css']:
        response = client.get(path)
        assert response.status_code == 200, path


def test_base_template_declares_manifest_and_registers_worker(client):
    page = client.get('/help')
    assert page.status_code == 200
    assert '<link rel="manifest" href="/manifest.webmanifest">' in page.text
    assert '/static/pwa-register.js?v=l189-w809' in page.text
    assert 'offline-indicator.css?v=l189-w809' in page.text


def test_service_worker_script_passes_node_harness():
    if shutil.which('node') is None:
        pytest.skip('node 不在 PATH 中')
    result = subprocess.run(['node', str(ROOT / 'tests' / 'pwa_service_worker.test.mjs')],
                            capture_output=True, text=True, encoding='utf-8', timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'pwa service worker: 12 passed' in result.stdout
