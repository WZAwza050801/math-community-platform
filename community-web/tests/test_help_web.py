import re

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'help.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'help-isolated-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def test_public_help_has_reachable_sections_and_account_destinations(client):
    page = client.get('/help')
    assert page.status_code == 200
    assert '<h1>使用帮助</h1>' in page.text
    for section in ('about', 'reading', 'writing', 'math', 'history', 'review', 'appeal'):
        assert f'href="#{section}"' in page.text
        assert f'id="{section}"' in page.text
    assert '关于平台' in page.text
    assert '样例账号' not in page.text
    for path in ('/', '/problems', '/discussions?sort=new', '/search', '/news'):
        assert f'href="{path}"' in page.text
    assert r'\(x^2+1\)' in page.text and '$$x^2+1$$' in page.text
    for path in ('/account', '/account/posts', '/account/corrections', '/account/reports', '/account/reputation'):
        login_url = f'/login?next={path}'
        assert f'href="{login_url}"' in page.text
        assert client.get(login_url).status_code == 200
    assert client.get('/communities').status_code == 200


def test_help_navigation_for_guest_and_logged_in_user(client):
    home = client.get('/')
    assert home.text.count('href="/help"') == 2
    help_page = client.get('/help')
    header = re.search(r'<header class="mast">(.*?)</header>', help_page.text, re.S).group(1)
    assert len(re.findall(r'href="/help"[^>]*aria-current="page"', header)) == 2
    response = client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False)
    assert response.status_code == 303
    assert 'href="/help">使用帮助' in client.get('/account').text
    page = client.get('/help')
    assert 'no-store' in page.headers['cache-control']
    for path in ('/account', '/account/posts', '/account/corrections', '/account/reports', '/account/reputation'):
        assert f'href="{path}"' in page.text
        assert client.get(path).status_code == 200


@pytest.mark.parametrize('path', ['/account/corrections', '/account/reports'])
def test_help_guest_private_link_returns_to_requested_page_after_login(client, path):
    assert client.get('/login', params={'next': path}).status_code == 200
    response = client.post('/login', data={
        'email': 'lin.an@campus.example', 'password': 'fixture-password', 'next': path,
    }, follow_redirects=False)
    assert response.status_code == 303 and response.headers['location'] == path
    assert client.get(path).status_code == 200
