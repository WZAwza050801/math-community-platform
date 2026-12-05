"""Additional standalone-app checks for the experimental research boundary."""
import sqlite3

from fastapi.testclient import TestClient

from test_research_role_boundary_l184 import guarded_site  # noqa: F401
from site_app.main import create_app


def test_standalone_research_responses_do_not_cache_candidates(guarded_site):
    wrapped, index = guarded_site
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    app.state.lookup_research_index = lambda uid: None
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'reviewer-session')
        for path in ('/api/v1/problems/p-private', '/api/v1/problems',
                     '/api/v1/search?q=Private%20marker&scope=problem', '/api/v1/sources/s-private',
                     '/problems/p-private', '/search?q=Private%20marker&scope=problem', '/staff/problems'):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 200, path
            assert 'Private' in response.text, path
            assert 'no-store' in response.headers.get('cache-control', ''), path
        with sqlite3.connect(index) as db:
            db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
        for path in ('/api/v1/problems/p-private', '/api/v1/sources/s-private', '/problems/p-private'):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 404 and 'Private marker' not in response.text
            assert 'no-store' in response.headers.get('cache-control', ''), path
        static = client.get('/static/problem-page.css')
        assert static.status_code == 200 and 'no-store' not in static.headers.get('cache-control', '')


def test_standalone_guard_disabled_closes_candidate_reads(guarded_site):
    wrapped, _ = guarded_site
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    app.state.research_role_guard = False
    with TestClient(app, base_url='https://campus.example.edu') as client:
        for token in (None, 'member-session', 'reviewer-session'):
            client.cookies.clear()
            if token:
                client.cookies.set('session', token)
            response = client.get('/api/v1/problems/p-private')
            assert response.status_code == 404 and 'Private marker statement' not in response.text
            assert 'no-store' in response.headers.get('cache-control', '')
