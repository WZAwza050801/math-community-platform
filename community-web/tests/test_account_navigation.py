import re
import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client, email):
    response = client.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False)
    assert response.status_code == 303


@pytest.mark.parametrize('email, editor', [
    ('qiao.bei@outside.example', False),
    ('r@campus.example', True),
])
def test_account_links_are_accessible_for_their_owner(client, email, editor):
    guest = client.get('/account', follow_redirects=False)
    assert guest.status_code == 303 and guest.headers['location'] == '/login?next=/account'
    login(client, email)
    page = client.get('/account')
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    article = page.text.split('<article', 1)[1].split('</article>', 1)[0]
    links = re.findall(r'<a href="([^"]+)"', article)
    assert '/communities' in links and '/communities/number-theory/compose' not in links
    assert ('/staff/problems' in links) is editor
    for href in links:
        assert client.get(href, follow_redirects=False).status_code == 200, href


def test_unverified_and_staging_account_does_not_advertise_unavailable_news_or_demo_mail(client):
    login(client, 'qiao.bei@outside.example')
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE users SET email_verified=0 WHERE handle='qiao-bei'")
        conn.execute("UPDATE communities SET slug='algebra' WHERE slug='number-theory'")
    client.app.state.settings = replace(client.app.state.settings, env='staging')
    page = client.get('/account')
    assert '邮箱尚未验证' in page.text
    assert 'href="/account/news"' not in page.text
    assert '演示环境不会向外发送邮件' not in page.text
    assert client.get('/communities').status_code == 200
    assert 'href="/communities/algebra"' in client.get('/communities').text
