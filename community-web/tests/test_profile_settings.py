import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'profile-settings.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'profile-settings-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    return result.json()['token']


def csrf(response):
    assert 'no-store' in response.headers['cache-control']
    return re.search(r'name="profileCsrf" value="([^"]+)"', response.text).group(1)


def nickname(client, handle):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        return conn.execute('SELECT nickname FROM users WHERE handle=?', (handle,)).fetchone()[0]


def test_profile_form_checks_current_session_and_preserves_failed_input(client):
    login(client, 'lin.an@campus.example')
    old_token = csrf(client.get('/account/profile'))
    values = {'nickname': '合成资料名', 'bio': '保留 <草稿>', 'researchAreas': '数论, 代数'}
    missing = client.post('/account/profile', data=values)
    assert missing.status_code == 403 and '保留 &lt;草稿&gt;' in missing.text
    login(client, 'qiao.bei@outside.example')
    before = nickname(client, 'qiao-bei')
    stale = client.post('/account/profile', data={**values, 'profileCsrf': old_token})
    assert stale.status_code == 403 and '核对当前账号' in stale.text
    assert '合成资料名' in stale.text and '保留 &lt;草稿&gt;' in stale.text
    assert nickname(client, 'qiao-bei') == before
    current = csrf(stale)
    invalid = client.post('/account/profile', data={**values, 'nickname': '', 'profileCsrf': current})
    assert invalid.status_code == 422 and '保留 &lt;草稿&gt;' in invalid.text
    saved = client.post('/account/profile', data={**values, 'profileCsrf': current}, follow_redirects=False)
    assert saved.status_code == 303 and saved.headers['location'] == '/users/qiao-bei'
    assert nickname(client, 'qiao-bei') == values['nickname']
    assert nickname(client, 'lin-an') != values['nickname']

    client.post('/logout')
    expired = client.post('/account/profile', data={**values, 'profileCsrf': current})
    assert expired.status_code == 401 and '保留 &lt;草稿&gt;' in expired.text
    assert '请先复制保存' in expired.text and 'type="submit">保存' not in expired.text


def test_profile_api_cookie_requires_csrf_bearer_remains_compatible(client):
    token = login(client, 'lin.an@campus.example')
    current = csrf(client.get('/account/profile'))
    body = {'nickname': 'API 资料名', 'bio': '公开简介', 'researchAreas': ['数论']}
    assert client.put('/api/v1/me', json=body).status_code == 403
    assert client.put('/api/v1/me', headers={'X-CSRF-Token': 'wrong'}, json=body).status_code == 403
    assert client.put('/api/v1/me', headers={'X-CSRF-Token': current}, json=body).status_code == 200
    assert client.put('/api/v1/me', headers={'Authorization': 'Bearer ' + token}, json=body).status_code == 200
    assert client.put('/api/v1/me', headers={'Authorization': 'Bearer invalid'}, json=body).status_code == 401
