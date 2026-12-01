import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'directory.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'directory-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def test_directory_filters_names_and_preserves_public_counts(client):
    groups = client.get('/api/v1/communities').json()['groups']
    nt = next(item for group in groups for item in group['communities'] if item['slug'] == 'number-theory')
    page = client.get('/communities', params={'q': 'number-theory'})
    assert page.status_code == 200 and 'name="q"' in page.text
    section = re.search(r'<div data-community="number-theory">(.*?)</div>', page.text, re.S).group(1)
    assert f'公开主题 {nt["topicCount"]}' in section and '数论' in section
    assert 'data-community="homotopy"' not in page.text
    assert '<details open>' in page.text and '清除搜索' in page.text


def test_directory_empty_hidden_and_untrusted_query(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET visibility='private' WHERE slug='number-theory'")
    page = client.get('/communities', params={'q': 'number-theory'})
    assert 'data-community="number-theory"' not in page.text and '没有匹配的专题' in page.text
    page = client.get('/communities', params={'q': '<img src=x onerror=alert(1)>'})
    assert '<img src=x onerror=alert(1)>' not in page.text and '&lt;img' in page.text
    assert client.get('/communities', params={'q': 'x' * 101}).status_code == 422
