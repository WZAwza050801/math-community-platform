import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    with TestClient(create_app()) as result:
        yield result


def test_problem_detail_keeps_source_escaped_and_loads_local_renderer(client):
    source = r'On $\R^n$, see $x^2$ and <img src=x onerror=alert(1)>.'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE problems SET statement=? WHERE problem_uid=?', (source, 'Q-A'))
    page = client.get('/problems/Q-A')
    assert page.status_code == 200
    assert '/static/vendor/katex/katex.min.js' in page.text
    assert '/static/problem-math.js' in page.text
    assert 'data-problem-math' in page.text
    assert '$\\R^n$' in page.text
    assert '&lt;img src=x onerror=alert(1)&gt;' in page.text
    assert '<img src=x' not in page.text
    assert client.get('/api/v1/problems/Q-A').json()['statement'] == source


def test_list_and_detail_keep_problem_navigation(client):
    listing = client.get('/problems')
    assert listing.status_code == 200
    assert '/problems/Q-A' in listing.text
    detail = client.get('/problems/Q-A')
    assert '/discussions/102' in detail.text
    assert '来源' in detail.text and '时间线' in detail.text
