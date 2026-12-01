import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'appearance.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'appearance-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def test_appearance_is_optional_client_side_enhancement(client):
    guest = client.get('/discussions/102?postNumber=3')
    assert guest.status_code == 200
    assert '/static/appearance.js' in guest.text and '/static/appearance.css' in guest.text
    assert client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}, follow_redirects=False).status_code == 303
    page = client.get('/account')
    assert 'data-appearance-mode disabled' in page.text
    assert 'data-appearance-privacy disabled' in page.text
    assert 'data-private-identity' in page.text and 'data-unread-badge' in page.text
    assert '不改变登录状态或内容权限' in page.text
    assert client.get('/api/v1/me').status_code == 200
