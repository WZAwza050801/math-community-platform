"""Private research role boundary, exercised only on synthetic local databases."""
import importlib
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect, hash_password, init_db, reindex, seed_demo
from site_app.problem_editorial_store import digest, initialize, save_draft


@pytest.fixture
def guarded_site(tmp_path, monkeypatch):
    index, editorial = tmp_path / 'site.sqlite', tmp_path / 'editorial.sqlite'
    init_db(index)
    with connect(index) as db:
        seed_demo(db)
        db.executescript('''
          CREATE TABLE research_meta (uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
            statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
          CREATE TABLE research_cards (id TEXT,canonical_uid TEXT);
          CREATE TABLE research_events (id INTEGER,uid TEXT,kind TEXT,year TEXT,source_card TEXT,source_arxiv TEXT,source_url TEXT);
          INSERT INTO problems VALUES('p-private','Private marker title','Private marker statement','','pending_verification','overall',NULL,'[]');
          INSERT INTO problems VALUES('p-public','Public marker title','Public marker statement','','pending_verification','overall',NULL,'[]');
          INSERT INTO research_meta(uid,rep_card) VALUES('p-private','c1');
          INSERT INTO research_cards VALUES('c1','p-private');
          INSERT INTO topic_problems(problem_uid,topic_id,post_number) VALUES('p-private',102,3);
          UPDATE news SET problem_uids='["p-private","Q-A"]' WHERE id='news-demo-01';
          INSERT INTO sources VALUES('s-private','p-private','Private source','position','https://example.invalid/private');
          INSERT INTO sources VALUES('s-public','p-public','Public source','position','https://example.invalid/public');
          INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified,roles)
            VALUES('member','member','member@example.invalid','x','Member',1,1,'[]'),
                  ('reviewer','reviewer','reviewer@example.invalid','x','Reviewer',1,1,'["archive_editor"]'),
                  ('staff','staff','staff@example.invalid','x','Staff',1,1,'["staff"]'),
                  ('verifier','verifier','verifier@example.invalid','x','Verifier',1,1,'["overall_verifier"]'),
                  ('news-editor','news-editor','news-editor@example.invalid','x','News Editor',1,1,'["news_editor"]'),
                  ('privileged','privileged','privileged@example.invalid','x','Privileged',1,1,'["staff","archive_editor"]');
          INSERT INTO sessions VALUES('member-session','member',1,'member-csrf','2999-01-01T00:00:00Z'),
            ('reviewer-session','reviewer',1,'reviewer-csrf','2999-01-01T00:00:00Z'),
            ('staff-session','staff',1,'staff-csrf','2999-01-01T00:00:00Z'),
            ('verifier-session','verifier',1,'verifier-csrf','2999-01-01T00:00:00Z'),
            ('news-editor-session','news-editor',1,'news-editor-csrf','2999-01-01T00:00:00Z'),
            ('privileged-session','privileged',1,'privileged-csrf','2999-01-01T00:00:00Z');
        ''')
        reindex(db)
    initialize(index, editorial)
    save_draft(editorial, 'p-private', digest('Private marker statement'), 'Private draft title',
               '<!-- problem-markdown-v1 -->\n## Draft\n\nPrivate draft marker.', 'machine', status='pending_review')
    for key, value in {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
                       'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://campus.example.edu',
                       'SESSION_SECRET': 'x' * 40, 'PROBLEM_EDITORIAL_DB': str(editorial),
                       'PROBLEM_RESEARCH_ROLE_GUARD': '1'}.items():
        monkeypatch.setenv(key, value)
    for key in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB'):
        monkeypatch.delenv(key, raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app, base_url='https://campus.example.edu') as client:
        yield client, index


def test_member_cannot_read_unpublished_problem_projection(guarded_site):
    client, _ = guarded_site
    assert client.get('/api/v1/problems/p-private').status_code == 401
    client.cookies.set('session', 'member-session')
    for path in ('/api/v1/problems/p-private', '/problems/p-private', '/api/v1/sources/s-private',
                 '/sources/s-private', '/internal/editorial/p-private', '/internal%2Feditorial/p-private', '/internal/cards'):
        result = client.get(path)
        assert result.status_code == 404, (path, result.status_code)
        assert 'Private marker' not in result.text and 'Private draft marker' not in result.text
        assert 'no-store' in result.headers.get('cache-control', '')
    assert client.get('/api/v1/problems/p-public').status_code == 404
    assert client.get('/api/v1/sources/s-public').status_code == 404
    listing = client.get('/api/v1/problems').json()
    assert listing['items'] == []
    for scope in ('all', 'problem'):
        found = client.get('/api/v1/search', params={'q': 'Private marker', 'scope': scope})
        assert found.status_code == 200 and found.json()['items'] == []
    assert 'Private marker title' not in client.get('/search', params={'q': 'Private marker'}).text
    assert client.get('/api/v1/problems/p-private', headers={'X-Role': 'archive_editor'}).status_code == 404


def test_unauthorized_event_error_does_not_disclose_candidate(guarded_site):
    client, _ = guarded_site
    for role in ('member', 'verifier'):
        client.cookies.set('session', role + '-session')
        for prefix in ('/staff/problems/', '/api/v1/staff/problems/'):
            hidden = client.post(prefix + 'p-private/events', data={'kind': 'invalid'})
            missing = client.post(prefix + 'p-missing/events', data={'kind': 'invalid'})
            assert hidden.status_code == missing.status_code == 404
            assert 'Private marker' not in hidden.text
            assert hidden.text == missing.text
    client.cookies.set('session', 'reviewer-session')
    assert 'Private marker title' in client.post('/staff/problems/p-private/events', data={'kind': 'invalid'}).text


def test_reviewer_role_controls_candidate_and_rechecks_revocation(guarded_site):
    client, index = guarded_site
    for role in ('reviewer', 'privileged'):
        client.cookies.set('session', role + '-session')
        assert client.get('/api/v1/problems/p-private').json()['statement'] == 'Private marker statement'
        assert 'Private draft marker' in client.get('/internal/editorial/p-private').text
        assert client.get('/api/v1/search', params={'q': 'Private marker', 'scope': 'problem'}).json()['items']
    client.cookies.set('session', 'staff-session')
    assert client.get('/api/v1/problems/p-private').status_code == 404
    with sqlite3.connect(index) as db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
    client.cookies.set('session', 'reviewer-session')
    assert client.get('/api/v1/problems/p-private').status_code == 404
    assert client.get('/internal/editorial/p-private').status_code == 404


def test_community_reads_hide_research_associations_but_preserve_discussions(guarded_site):
    client, _ = guarded_site
    client.cookies.set('session', 'member-session')
    detail = client.get('/api/v1/discussions/102')
    window = client.get('/api/v1/discussions/102/post-window', params={'postNumber': 3})
    assert detail.status_code == window.status_code == 200
    assert detail.json()['posts'] and window.json()['posts']
    assert detail.json()['problemUids'] == window.json()['problemUids'] == []
    assert 'p-private' not in client.get('/discussions/102?postNumber=3').text
    news = client.get('/api/v1/news/news-demo-01')
    assert news.status_code == 200 and news.json()['problemUids'] == []
    assert 'p-private' not in client.get('/news/news-demo-01').text
    client.cookies.set('session', 'reviewer-session')
    assert 'p-private' in client.get('/api/v1/discussions/102').json()['problemUids']
    assert 'p-private' in client.get('/api/v1/news/news-demo-01').json()['problemUids']


def test_open_discussion_guard_detects_loss_of_research_role(guarded_site):
    client, index = guarded_site
    client.cookies.set('session', 'reviewer-session')
    page = client.get('/discussions/102?postNumber=3')
    assert page.status_code == 200
    assert 'p-private' in page.text and 'data-research-link' in page.text
    signature = re.search(r'data-discussion-guard="([0-9a-f]{64})"', page.text).group(1)
    with sqlite3.connect(index) as db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
    updated = client.get('/discussions/102?postNumber=3', headers={'X-Discussion-View-Check': '1'})
    assert updated.status_code == 200 and updated.json()['signature'] != signature
    assert 'p-private' not in client.get('/discussions/102?postNumber=3').text


@pytest.mark.skipif(not __import__('pathlib').Path(r'C:\Python313\python.exe').exists()
                    or not __import__('pathlib').Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe').exists(),
                    reason='Local Chrome and browser-test Python are unavailable')
def test_browser_hides_open_research_links_when_role_is_revoked(guarded_site):
    import json
    import os
    from pathlib import Path
    import socket
    import subprocess
    import sys
    import threading
    import time
    import uvicorn

    client, index = guarded_site

    async def trusted_proxy_fixture(scope, receive, send):
        if scope['type'] == 'http':
            scope = dict(scope)
            scope['scheme'] = 'https'
            scope['headers'] = [(key, b'campus.example.edu' if key.lower() == b'host' else value)
                                for key, value in scope['headers']]
        await client.app(scope, receive, send)

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    base = 'http://127.0.0.1:' + str(listener.getsockname()[1])
    server = uvicorn.Server(uvicorn.Config(trusted_proxy_fixture, log_level='error', lifespan='off', ws='none'))
    thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            threading.Event().wait(.05)
        assert server.started, 'Synthetic loopback test server did not start'
        script = Path(__file__).resolve().parents[1] / 'docs' / 'tuesday-demo' / 'research-role-browser.py'
        timeout = 90  # Functional checks took 32s; leave bounded time for Chrome and driver shutdown.
        try:
            result = subprocess.run([r'C:\Python313\python.exe', str(script), base, str(index),
                                     os.environ.get('RESEARCH_ROLE_SCREENSHOTS', '')],
                                    capture_output=True, text=True, encoding='utf-8', timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise AssertionError(
                f'Role browser timed out after {error.timeout}s; stdout={error.stdout!r}; stderr={error.stderr!r}'
            ) from error
        assert result.returncode == 0, result.stderr
        assert 'stage=browser-closed' in result.stderr, result.stderr
        assert 'stage=driver-stopped' in result.stderr, result.stderr
        checks = json.loads(result.stdout)
        assert [item['width'] for item in checks] == [1100, 390]
        assert all(item['research_links_hidden_after_revocation'] and item['fresh_discussion_still_available']
                   for item in checks)
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        if thread.is_alive():
            print('Research role test server did not stop within 15s; forcing its local shutdown.',
                  file=sys.stderr, flush=True)
            server.force_exit = True
            listener.close()
            thread.join(timeout=15)
        else:
            listener.close()
        assert not thread.is_alive(), 'Synthetic loopback test server thread is still alive after forced shutdown'


def test_reviewer_cursors_are_rejected_after_role_revocation(guarded_site):
    client, index = guarded_site
    client.cookies.set('session', 'reviewer-session')
    listing = client.get('/api/v1/problems', params={'limit': 1}).json()
    search = client.get('/api/v1/search', params={'q': 'marker', 'scope': 'problem', 'limit': 1}).json()
    assert listing['nextCursor'] and search['nextCursor']
    with sqlite3.connect(index) as db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
    for path, params in [('/api/v1/problems', {'limit': 1, 'cursor': listing['nextCursor']}),
                         ('/api/v1/search', {'q': 'marker', 'scope': 'problem', 'limit': 1,
                                             'cursor': search['nextCursor']})]:
        response = client.get(path, params=params)
        assert response.status_code == 409 and 'Private marker' not in response.text


def test_member_cannot_probe_or_link_hidden_problem_during_topic_creation(guarded_site):
    client, index = guarded_site
    client.cookies.set('session', 'member-session')
    headers = {'X-CSRF-Token': 'member-csrf'}
    base = {'communityId': 'number-theory', 'title': 'Community discussion',
            'sourceMarkdown': 'A harmless community message.', 'intentId': 'guard-topic-test-01'}
    hidden = client.post('/api/v1/discussions', headers=headers, json={**base, 'problemUid': 'p-private'})
    missing = client.post('/api/v1/discussions', headers=headers, json={**base, 'problemUid': 'p-missing'})
    assert hidden.status_code == missing.status_code == 422
    assert hidden.json() == missing.json()
    with sqlite3.connect(index) as db:
        assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id='guard-topic-test-01'").fetchone()[0] == 0
    regular = client.post('/api/v1/discussions', headers=headers, json=base)
    assert regular.status_code == 200
    client.cookies.set('session', 'reviewer-session')
    allowed = client.post('/api/v1/discussions', headers={'X-CSRF-Token': 'reviewer-csrf'},
                          json={**base, 'problemUid': 'p-private', 'intentId': 'guard-topic-reviewer-01'})
    assert allowed.status_code == 200


def test_member_news_submission_cannot_probe_hidden_problem(guarded_site):
    client, index = guarded_site
    client.cookies.set('session', 'member-session')
    base = {'title': 'A synthetic news item', 'summary': 'Summary', 'body': 'Body',
            'sourceName': 'Synthetic source', 'sourceUrl': 'https://example.invalid/news',
            'intentId': 'guard-news-test-01'}
    hidden = client.post('/api/v1/news/submissions', json={**base, 'problemUid': 'p-private'})
    missing = client.post('/api/v1/news/submissions', json={**base, 'problemUid': 'p-missing'})
    assert hidden.status_code == missing.status_code == 422
    assert hidden.json() == missing.json()
    with sqlite3.connect(index) as db:
        assert db.execute("SELECT COUNT(*) FROM news WHERE title='A synthetic news item'").fetchone()[0] == 0
    assert client.post('/api/v1/news/submissions', json=base).status_code == 200


def test_news_editor_without_research_role_cannot_read_or_probe_links(guarded_site):
    client, index = guarded_site
    with sqlite3.connect(index) as db:
        db.execute("UPDATE news SET state='draft' WHERE id='news-demo-01'")
    client.cookies.set('session', 'news-editor-session')
    assert all(item['id'] != 'news-demo-01' for item in client.get('/api/v1/staff/news').json()['items'])
    assert 'news-demo-01' not in client.get('/staff/news').text
    assert client.get('/staff/news?edit=news-demo-01').status_code == 404
    base = {'title': 'Independent news', 'summary': 'Summary', 'body': 'Body',
            'sourceName': 'Synthetic source', 'sourceUrl': 'https://example.invalid/independent',
            'intentId': 'guard-editor-news-01'}
    hidden = client.post('/api/v1/staff/news', json={**base, 'problemUid': 'p-private'})
    missing = client.post('/api/v1/staff/news', json={**base, 'problemUid': 'p-missing'})
    assert hidden.status_code == missing.status_code == 422 and hidden.json() == missing.json()
    batch = client.post('/api/v1/staff/news/ingest', json={'intentId': 'guard-ingest-01',
                        'items': [{**base, 'problemUids': ['p-private']}]})
    assert batch.status_code == 422
    assert client.post('/api/v1/staff/news/news-demo-01', json={**base, 'expectedVersion': 1}).status_code == 404
    assert client.post('/api/v1/staff/news/news-demo-01/publish', json={'expectedVersion': 1}).status_code == 404
    independent = client.post('/api/v1/staff/news', json=base)
    assert independent.status_code == 200
    assert any(item['id'] == independent.json()['newsId'] for item in client.get('/api/v1/staff/news').json()['items'])
    with sqlite3.connect(index) as db:
        db.execute('UPDATE news SET problem_uids=? WHERE id=?', ('invalid-json', independent.json()['newsId']))
    assert all(item['id'] != independent.json()['newsId'] for item in client.get('/api/v1/staff/news').json()['items'])
    assert client.get('/staff/news?edit=' + independent.json()['newsId']).status_code == 404


def test_research_export_requires_current_role_and_rechecks_revocation(guarded_site, tmp_path, monkeypatch):
    from site_app import account_export
    from site_app.research_review_l188 import add, initialize as initialize_reviews
    client, index = guarded_site
    review_path = tmp_path / 'reviews.sqlite'
    initialize_reviews(review_path)
    add(review_path, 'p-private', 'reviewer', 'guard-review-intent-001', 'comment',
        'Private review marker', 'a' * 64, 1)
    monkeypatch.setenv('PROBLEM_REVIEW_DB', str(review_path))
    with sqlite3.connect(index) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        db.execute("UPDATE users SET password_hash=? WHERE forum_user_id='reviewer'",
                   (hash_password('fixture-password', 'reviewer'),))
    client.cookies.set('session', 'reviewer-session')
    form = {'csrf': 'reviewer-csrf', 'handle': 'reviewer', 'password': 'fixture-password'}
    granted = client.post('/account/export', data=form)
    assert granted.status_code == 200 and 'Private review marker' in granted.text
    original = account_export.build_export
    def revoke_after_snapshot(conn, user, research_path=None):
        data = original(conn, user, research_path)
        with sqlite3.connect(index) as other:
            other.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
        return data
    monkeypatch.setattr(account_export, 'build_export', revoke_after_snapshot)
    revoked = client.post('/account/export', data=form)
    assert revoked.status_code == 409 and 'Private review marker' not in revoked.text
    monkeypatch.setattr(account_export, 'build_export', original)
    limited = client.post('/account/export', data=form)
    assert limited.status_code == 200 and 'Private review marker' not in limited.text
    assert 'research_review_database' in limited.json()['omitted']
