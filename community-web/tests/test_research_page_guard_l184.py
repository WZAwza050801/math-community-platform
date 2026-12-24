"""Candidate-page guard must only be emitted for the protected successful page."""
from test_research_role_boundary_l184 import guarded_site
import sqlite3


def test_guard_is_scoped_to_authorized_candidate_page(guarded_site):
    client, _ = guarded_site
    client.cookies.set('session', 'reviewer-session')
    page = client.get('/problems/p-private')
    assert page.status_code == 200
    assert 'research-rechecking' in page.text
    assert 'research-page-guard-l184.js' in page.text
    assert 'research-recheck-status' in page.text
    assert 'hidden role="status" aria-live="polite">正在核对访问权限…</p>' in page.text
    assert 'data-research-owner="reviewer"' in page.text
    assert 'no-store' in page.headers['cache-control']
    editorial = client.get('/internal/editorial/p-private')
    assert editorial.status_code == 200 and 'research-recheck-status' in editorial.text
    missing = client.get('/problems/p-missing')
    assert missing.status_code == 404 and 'research-recheck-status' not in missing.text
    client.cookies.set('session', 'member-session')
    denied = client.get('/problems/p-private')
    assert denied.status_code == 404 and 'research-recheck-status' not in denied.text


def test_lightweight_recheck_enforces_role_and_resource_existence(guarded_site, tmp_path, monkeypatch):
    client, index = guarded_site
    client.cookies.set('session', 'reviewer-session')
    path = '/api/v1/research-page-access'
    for kind, uid in (('cards', ''), ('card', 'c1'), ('editorial_queue', ''), ('editorial', 'p-private')):
        response = client.get(path, params={'kind': kind, 'uid': uid})
        assert response.status_code == 204 and 'no-store' in response.headers['cache-control']
    for kind, uid in (('card', 'absent'), ('editorial', 'absent'), ('index', 'not-allowed'), ('bad', '')):
        assert client.get(path, params={'kind': kind, 'uid': uid}).status_code == 404
    assert client.get(path, params={'kind': 'index'}).status_code == 503
    metadata = tmp_path / 'metadata.sqlite'
    with sqlite3.connect(metadata) as db:
        db.execute('CREATE TABLE canonical_problem(canonical_uid TEXT)')
    monkeypatch.setenv('PROBLEM_METADATA_DB', str(metadata))
    assert client.get(path, params={'kind': 'index'}).status_code == 204
    client.cookies.set('session', 'member-session')
    for kind, uid in (('index', ''), ('card', 'c1'), ('card', 'absent'), ('editorial', 'p-private')):
        assert client.get(path, params={'kind': kind, 'uid': uid}).status_code == 404
    client.cookies.set('session', 'reviewer-session')
    with sqlite3.connect(index) as db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
    assert client.get(path, params={'kind': 'editorial', 'uid': 'p-private'}).status_code == 404


def test_researcher_listing_guard_does_not_block_member_pages(guarded_site):
    client, _ = guarded_site
    for session, guarded in (('reviewer-session', True), ('member-session', False)):
        client.cookies.set('session', session)
        for path in ('/problems', '/search?scope=problem&q=p-private'):
            response = client.get(path)
            assert response.status_code == 200
            assert ('id="research-recheck-status"' in response.text) is guarded
