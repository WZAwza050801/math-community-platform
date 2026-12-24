"""Experimental cross-service links only reference the author's public topics."""
import sqlite3
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from test_public_catalog_l184 import guarded_site, public_upstream  # noqa: F401


def test_author_links_public_discussion_to_exact_current_snapshot(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with sqlite3.connect(index) as db:
        db.execute("UPDATE topics SET author_id='member',state='published',visibility='public' WHERE id=102")
        db.execute("UPDATE posts SET author_id='member',state='published' WHERE topic_id=102 AND post_number=1")
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        before = client.get('/api/v1/published-problems/OP-1').json()
        assert before['discussions'] == []
        payload = {'csrf': 'member-csrf', 'topicId': '102', 'projectionHash': before['projectionHash']}
        assert client.post('/published-problems/OP-1/discussion-links', data={**payload, 'csrf': 'wrong'},
                           follow_redirects=False).status_code == 403
        client.cookies.set('session', 'staff-session')
        assert client.post('/published-problems/OP-1/discussion-links', data={**payload, 'csrf': 'staff-csrf'},
                           follow_redirects=False).status_code == 404
        client.cookies.set('session', 'member-session')
        added = client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False)
        assert added.status_code == 303
        assert client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False).status_code == 303
        linked = client.get('/api/v1/published-problems/OP-1').json()['discussions']
        assert len(linked) == 1 and linked[0]['topicId'] == 102
        reverse = client.get('/api/v1/discussions/102/published-problems')
        assert reverse.status_code == 200
        assert reverse.json()['items'] == [{'problemId': 'OP-1', 'title': before['identity']['title']}]
        assert 'no-store' in reverse.headers['cache-control']
        assert '/discussions/102' in client.get('/published-problems/OP-1').text
        client.cookies.set('session', 'staff-session')
        assert client.get('/api/v1/published-problems/OP-1').json()['discussions'][0]['topicId'] == 102
        client.cookies.set('session', 'member-session')
        handler.changed = True
        changed = client.get('/api/v1/published-problems/OP-1').json()
        assert changed['discussions'] == [] and changed['projectionHash'] != before['projectionHash']
        assert client.get('/api/v1/discussions/102/published-problems').json()['items'] == []
        assert client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False).status_code == 409
        handler.changed = False
        with sqlite3.connect(index) as db:
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=1")
        assert client.get('/api/v1/published-problems/OP-1').json()['discussions'] == []
        assert client.get('/api/v1/discussions/102/published-problems').json()['items'] == []
        with sqlite3.connect(index) as db:
            db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=1")
        with sqlite3.connect(index) as db:
            db.execute("UPDATE topics SET visibility='private' WHERE id=102")
        assert client.get('/api/v1/published-problems/OP-1').json()['discussions'] == []
        assert client.get('/api/v1/discussions/102/published-problems').json()['items'] == []
        assert client.post('/published-problems/OP-1/discussion-links', data={**payload, 'action': 'unlink'},
                           follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            db.execute("UPDATE topics SET visibility='public' WHERE id=102")
        assert client.get('/api/v1/published-problems/OP-1').json()['discussions'] == []
        with sqlite3.connect(index) as db:
            db.execute("INSERT INTO decisions(id,subject_user_id,actor_id,rule_code,reason,points_delta,action,version,"
                       "appeal_state,restriction_kind,restriction_enabled,created_at) "
                       "VALUES('link-restriction','member','staff','test','test',0,'uphold',1,'none','posting',1,'2026')")
        assert client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False).status_code == 403
        assert client.post('/published-problems/OP-1/discussion-links', data={**payload, 'action': 'unlink'},
                           follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            db.execute("UPDATE decisions SET restriction_enabled=0 WHERE id='link-restriction'")
        assert client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False).status_code == 303
        handler.active = False
        assert client.get('/api/v1/discussions/102/published-problems').json()['items'] == []
        assert client.get('/api/v1/published-problems/OP-1').status_code == 404
        assert client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False).status_code == 404


def test_backlinks_paginate_past_withdrawn_candidates(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, _, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with sqlite3.connect(index) as db:
        db.execute("UPDATE topics SET author_id='member',state='published',visibility='public' WHERE id=102")
        db.execute("UPDATE posts SET author_id='member',state='published' WHERE topic_id=102 AND post_number=1")
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        snapshot = client.get('/api/v1/published-problems/OP-1').json()
        assert client.post('/published-problems/OP-1/discussion-links', data={
            'csrf': 'member-csrf', 'topicId': '102', 'projectionHash': snapshot['projectionHash']
        }, follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            db.executemany("""INSERT INTO public_catalog_discussions_l184
                SELECT service_key, ?, projection_hash, topic_id, actor_id, created_at, updated_at, active
                FROM public_catalog_discussions_l184 WHERE problem_id='OP-1'""",
                [(f'A-{number:02}',) for number in range(12)])
        first = client.get('/api/v1/discussions/102/published-problems').json()
        assert first['items'] == [] and first['nextPage'] == 1
        second = client.get('/api/v1/discussions/102/published-problems', params={'page': first['nextPage']}).json()
        assert second['items'] == [{'problemId': 'OP-1', 'title': snapshot['identity']['title']}]
        assert second['nextPage'] is None
        assert client.get('/api/v1/discussions/102/published-problems', params={'page': -1}).status_code == 422


def test_disabled_catalog_does_not_create_experimental_table(tmp_path, monkeypatch):
    from site_app.config import Settings
    monkeypatch.delenv('PUBLIC_RESEARCH_EXPERIMENT', raising=False)
    app = create_app(Settings('staging', tmp_path / 'disabled.sqlite', True, 'a' * 40, 'https://campus.example.edu'))
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app):
        with sqlite3.connect(app.state.settings.db_path) as db:
            assert db.execute("SELECT 1 FROM sqlite_master WHERE name='public_catalog_discussions_l184'").fetchone() is None


@pytest.mark.skipif(not Path(r'C:\Python313\python.exe').exists()
                    or not Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe').exists(),
                    reason='local browser fixture is unavailable')
def test_author_links_discussion_in_both_browser_viewports(guarded_site, public_upstream, monkeypatch, tmp_path):
    import uvicorn
    wrapped, index = guarded_site
    upstream, _, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with sqlite3.connect(index) as db:
        db.execute("UPDATE topics SET author_id='member',state='published',visibility='public' WHERE id=102")
        db.execute("UPDATE posts SET author_id='member',state='published' WHERE topic_id=102 AND post_number=1")
    with TestClient(app, base_url='https://campus.example.edu'):
        import hashlib
        service_key = hashlib.sha256(cert.read_bytes()).hexdigest()
        with sqlite3.connect(index) as db:
            db.executemany("""INSERT INTO public_catalog_discussions_l184
                (service_key,problem_id,projection_hash,topic_id,actor_id,created_at,updated_at,active)
                VALUES (?,?,'stale',102,'member','2026','2026',1)""",
                [(service_key, f'A-{number:02}') for number in range(12)])
        async def proxy(scope, receive, send):
            if scope['type'] == 'http':
                scope = dict(scope)
                scope['scheme'] = 'https'
                scope['headers'] = [(key, b'campus.example.edu' if key.lower() == b'host' else value)
                                    for key, value in scope['headers']]
            await app(scope, receive, send)

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(('127.0.0.1', 0))
        listener.listen(128)
        base = 'http://127.0.0.1:' + str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(proxy, log_level='error', lifespan='off', ws='none'))
        worker = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and worker.is_alive() and time.monotonic() < deadline:
                threading.Event().wait(.05)
            assert server.started
            script = Path(__file__).resolve().parents[1] / 'docs/tuesday-demo/catalog-backlinks-pagination-browser.py'
            out_path, err_path = tmp_path / 'backlinks.stdout', tmp_path / 'backlinks.stderr'
            with out_path.open('w', encoding='utf-8') as out, err_path.open('w', encoding='utf-8') as err:
                process = subprocess.Popen([r'C:\Python313\python.exe', str(script), base],
                                           stdout=out, stderr=err, env={**os.environ, 'PYTHONUTF8': '1'})
                try:
                    returncode = process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
                    process.wait(timeout=15)
                    stdout = out_path.read_text(encoding='utf-8')
                    stderr = err_path.read_text(encoding='utf-8')
                    raise AssertionError(f'Backlinks browser timed out after 60s; stdout={stdout!r}; stderr={stderr!r}') from None
            stdout = out_path.read_text(encoding='utf-8')
            stderr = err_path.read_text(encoding='utf-8')
            assert returncode == 0, stderr
            observed = json.loads(stdout)
            assert [row['width'] for row in observed] == [1100, 390]
            assert all(row['own_link_created'] and row['discussion_opened'] and row['backlink_opened'] for row in observed)
        finally:
            server.should_exit = True
            worker.join(timeout=15)
            listener.close()
            assert not worker.is_alive()
