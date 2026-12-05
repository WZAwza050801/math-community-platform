"""Campus candidate protection must not depend on an environment opt-in."""
import importlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

from test_research_role_boundary_l184 import guarded_site  # noqa: F401
from site_app.main import create_app


@pytest.mark.parametrize('guard_value', [None, '0', '1', 'invalid'])
def test_campus_default_candidate_boundary_for_six_identities(guarded_site, monkeypatch, guard_value):
    _, index = guarded_site
    if guard_value is None:
        monkeypatch.delenv('PROBLEM_RESEARCH_ROLE_GUARD', raising=False)
    else:
        monkeypatch.setenv('PROBLEM_RESEARCH_ROLE_GUARD', guard_value)
    with sqlite3.connect(index) as db:
        for actor, campus, verified in [('outside', 0, 1), ('unverified', 1, 0)]:
            db.execute('''INSERT INTO users
                (forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified,roles)
                VALUES(?,?,?,?,?,?,?,'[]')''',
                       (actor, actor, actor + '@example.invalid', 'x', actor, campus, verified))
            db.execute('INSERT INTO sessions VALUES(?,?,1,?,?)',
                       (actor + '-session', actor, actor + '-csrf', '2999-01-01T00:00:00Z'))
    import site_app.internal_archive as module
    module = importlib.reload(module)
    paths = ('/api/v1/problems/p-private', '/problems/p-private',
             '/api/v1/sources/s-private', '/internal/editorial/p-private')
    with TestClient(module.app, base_url='https://campus.example.edu') as client:
        for actor, denied in [(None, 401), ('outside', 403), ('unverified', 403),
                              ('member', 404), ('staff', 404),
                              ('reviewer', 404 if guard_value in ('0', 'invalid') else None)]:
            client.cookies.clear()
            if actor:
                client.cookies.set('session', actor + '-session')
            for path in paths:
                response = client.get(path, follow_redirects=False,
                                      headers={'X-Role': 'archive_editor'})
                expected = 303 if actor is None and not path.startswith('/api/') else denied
                assert response.status_code == (expected or 200), (guard_value, actor, path)
                assert 'no-store' in response.headers.get('cache-control', '')
                if denied:
                    assert 'Private marker' not in response.text
                    assert 'Private draft marker' not in response.text
                else:
                    assert 'Private' in response.text
            if denied:
                for path in ('/internal/editorial', '/internal/problem-index', '/internal/cards',
                             '/search?q=Private&scope=problem'):
                    response = client.get(path, follow_redirects=False)
                    if actor is None:
                        expected = 303
                    elif actor in ('outside', 'unverified'):
                        expected = 403
                    else:
                        expected = 200 if path.startswith('/search') else 404
                    assert response.status_code == expected
                    assert 'Private marker' not in response.text
                    assert 'Private draft marker' not in response.text
                    assert 'no-store' in response.headers.get('cache-control', '')
            for path in ('/api/v1/problems', '/api/v1/search?q=Private%20marker&scope=problem'):
                response = client.get(path, follow_redirects=False)
                if actor in ('member', 'staff') or (actor == 'reviewer' and denied):
                    assert response.status_code == 200 and response.json()['items'] == []
                elif actor == 'reviewer':
                    assert response.status_code == 200 and response.json()['items']
                else:
                    assert response.status_code == denied
                assert 'no-store' in response.headers.get('cache-control', '')


def test_regular_site_keeps_its_existing_public_problem_reads(guarded_site, monkeypatch):
    wrapped, _ = guarded_site
    monkeypatch.delenv('PROBLEM_RESEARCH_ROLE_GUARD', raising=False)
    app = create_app(wrapped.app.state.settings)
    with TestClient(app, base_url='https://campus.example.edu') as client:
        response = client.get('/api/v1/problems/p-public')
        assert response.status_code == 200
        assert response.json()['statement'] == 'Public marker statement'


def test_default_campus_boundary_rechecks_role_and_old_cursors(guarded_site, monkeypatch):
    _, index = guarded_site
    monkeypatch.delenv('PROBLEM_RESEARCH_ROLE_GUARD', raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'reviewer-session')
        assert client.get('/api/v1/problems/p-private').status_code == 200
        listing = client.get('/api/v1/problems', params={'limit': 1}).json()
        search = client.get('/api/v1/search', params={'q': 'marker', 'scope': 'problem', 'limit': 1}).json()
        assert listing['nextCursor'] and search['nextCursor']
        with sqlite3.connect(index) as db:
            db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
        for path in ('/api/v1/problems/p-private', '/problems/p-private',
                     '/internal/editorial/p-private',
                     '/api/v1/research-page-access?kind=editorial&uid=p-private'):
            response = client.get(path)
            assert response.status_code == 404
            assert 'Private marker' not in response.text and 'Private draft marker' not in response.text
            assert 'no-store' in response.headers.get('cache-control', '')
        for path, params in [('/api/v1/problems', {'limit': 1}),
                             ('/api/v1/search', {'q': 'marker', 'scope': 'problem', 'limit': 1})]:
            fresh = client.get(path, params=params)
            assert fresh.status_code == 200 and fresh.json()['items'] == []
            cursor = listing['nextCursor'] if path.endswith('problems') else search['nextCursor']
            stale = client.get(path, params={**params, 'cursor': cursor})
            assert stale.status_code == 409 and 'Private marker' not in stale.text
            assert 'no-store' in stale.headers.get('cache-control', '')


def test_disabled_guard_closes_configured_public_catalog_without_fetch(guarded_site, monkeypatch):
    wrapped, _ = guarded_site
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    app.state.research_role_guard = False
    app.state.public_catalog_port = 1

    def unexpected_fetch(*args, **kwargs):
        pytest.fail('Disabled catalog attempted to contact its upstream')

    monkeypatch.setattr('site_app.public_catalog_l184.httpx.Client', unexpected_fetch)
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'reviewer-session')
        response = client.get('/api/v1/published-problems/OP-1')
        assert response.status_code == 404
        assert 'no-store' in response.headers.get('cache-control', '')
