import re

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'navigation.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'navigation-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


@pytest.mark.parametrize(('path', 'href'), [
    ('/news', '/news'), ('/communities', '/communities'),
    ('/discussions', '/discussions?sort=new'), ('/problems', '/problems'),
])
def test_navigation_marks_current_section_and_keeps_native_mobile_menu(client, path, href):
    response = client.get(path)
    assert response.status_code == 200
    assert '<details class="sections-menu"' in response.text
    assert '<summary>栏目</summary>' in response.text
    header = re.search(r'<header class="mast">(.*?)</header>', response.text, re.S).group(1)
    assert len(re.findall(r'href="' + re.escape(href) + r'"[^>]*aria-current="page"', header)) == 2
    assert 'href="#content"' in response.text and 'role="search"' in response.text


def test_following_navigation_redirects_guests_and_marks_current_for_members(client):
    home = client.get('/')
    assert 'href="/account/following"' in home.text
    assert client.get('/account/following', follow_redirects=False).headers['location'].startswith('/login?next=')
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    page = client.get('/account/following')
    header = re.search(r'<header class="mast">(.*?)</header>', page.text, re.S).group(1)
    assert len(re.findall(r'href="/account/following"[^>]*aria-current="page"', header)) == 2
