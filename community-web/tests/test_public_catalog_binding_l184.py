"""Snapshot-bound contributions use the existing review path and transaction."""
import re
import sqlite3
from html import unescape

from fastapi.testclient import TestClient
from site_app.main import create_app
from test_public_catalog_l184 import guarded_site, public_upstream  # noqa: F401


def test_contribution_binding_survives_review_and_rejects_changed_snapshot(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with sqlite3.connect(index) as db:
        db.execute("UPDATE communities SET topic_premod=1 WHERE slug='number-theory'")
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        snap = client.get('/api/v1/published-problems/OP-1').json()
        digest = snap['projectionHash']
        page = client.get('/published-problems/OP-1')
        assert f'publishedProblem=OP-1&amp;publishedHash={digest}' in page.text
        query = {'publishedProblem': 'OP-1', 'publishedHash': digest, 'researchContributionKind': 'subquestion'}
        compose = client.get('/communities/number-theory/compose', params=query)
        assert compose.status_code == 200
        assert 'name="publishedProblem" value="OP-1"' in compose.text
        assert f'name="publishedHash" value="{digest}"' in compose.text
        assert f'publishedProblem=OP-1&amp;publishedHash={digest}' in compose.text
        intent = unescape(re.search(r'name="intentId" value="([^"]+)"', compose.text).group(1))
        payload = {'writeCsrf': 'member-csrf', 'intentId': intent, 'title': '绑定子问题',
                   'sourceMarkdown': '合成正文', 'researchContributionKind': 'subquestion',
                   'problemUid': '', 'attachmentIdsJson': '[]', 'publishedProblem': 'OP-1', 'publishedHash': digest}
        rejected = client.post('/communities/number-theory/compose', data={**payload, 'writeCsrf':'wrong', 'intentId':'bad-csrf'}, follow_redirects=False)
        assert rejected.status_code == 403 and '合成正文' in rejected.text
        malformed = client.post('/communities/number-theory/compose', data={**payload, 'publishedHash':'bad', 'intentId':'bad-hash'}, follow_redirects=False)
        assert malformed.status_code == 422 and '合成正文' in malformed.text
        result = client.post('/communities/number-theory/compose', data=payload, follow_redirects=False)
        assert result.status_code == 303
        assert client.post('/communities/number-theory/compose', data=payload, follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            topic_id, state = db.execute('SELECT id,state FROM topics WHERE intent_id=?', (intent,)).fetchone()
            assert state == 'pending'
            assert db.execute('SELECT COUNT(*) FROM public_catalog_discussions_l184 WHERE topic_id=?', (topic_id,)).fetchone()[0] == 1
        assert client.get('/api/v1/published-problems/OP-1').json()['discussions'] == []
        client.cookies.set('session', 'staff-session')
        approved = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers={'X-CSRF-Token':'staff-csrf'},
            json={'action':'approve','reason':'合成审核','expectedVersion':1,'intentId':'bind-review'})
        assert approved.status_code == 200
        client.cookies.set('session', 'member-session')
        assert any(item['topicId'] == topic_id for item in client.get('/api/v1/published-problems/OP-1').json()['discussions'])
        unlink = {'csrf': 'member-csrf', 'topicId': str(topic_id), 'projectionHash': digest, 'action': 'unlink'}
        assert client.post('/published-problems/OP-1/discussion-links', data=unlink, follow_redirects=False).status_code == 303
        assert client.post('/communities/number-theory/compose', data=payload, follow_redirects=False).status_code == 303
        assert client.get('/api/v1/published-problems/OP-1').json()['discussions'] == []
        assert client.post('/published-problems/OP-1/discussion-links', data={**unlink, 'action':'link'}, follow_redirects=False).status_code == 303
        handler.changed = True
        changed = client.get('/api/v1/published-problems/OP-1').json()
        assert changed['discussions'] == []
        conflict = client.post('/communities/number-theory/compose', data={**payload, 'publishedHash': changed['projectionHash']}, follow_redirects=False)
        assert conflict.status_code == 409 and '合成正文' in conflict.text
        stale = client.post('/communities/number-theory/compose', data={**payload, 'intentId':'stale-intent',
            'title':'应保留的标题','sourceMarkdown':'应保留的正文'}, follow_redirects=False)
        assert stale.status_code == 409 and '应保留的标题' in stale.text and '应保留的正文' in stale.text
        with sqlite3.connect(index) as db:
            assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id='stale-intent'").fetchone()[0] == 0
        handler.active = False
        gone = client.post('/communities/number-theory/compose', data={**payload, 'intentId':'withdrawn-intent'}, follow_redirects=False)
        assert gone.status_code == 409 and '合成正文' in gone.text


def test_failed_binding_rolls_back_topic_and_preserves_form(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, _, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        digest = client.get('/api/v1/published-problems/OP-1').json()['projectionHash']
        with sqlite3.connect(index) as db:
            db.execute("CREATE TRIGGER fail_catalog_link BEFORE INSERT ON public_catalog_discussions_l184 BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END")
        payload = {'writeCsrf': 'member-csrf', 'intentId':'binding-fail', 'title':'回滚标题',
                   'sourceMarkdown':'回滚正文', 'problemUid':'', 'attachmentIdsJson':'[]',
                   'publishedProblem':'OP-1', 'publishedHash':digest}
        response = client.post('/communities/number-theory/compose', data=payload, follow_redirects=False)
        assert response.status_code == 503 and '回滚标题' in response.text and '回滚正文' in response.text
        with sqlite3.connect(index) as db:
            assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id='binding-fail'").fetchone()[0] == 0
            db.execute('DROP TRIGGER fail_catalog_link')
        assert client.post('/communities/number-theory/compose', data=payload, follow_redirects=False).status_code == 303
        unbound = {**payload, 'intentId':'binding-discard', 'publishedHash':'invalid', 'discardPublishedBinding':'1'}
        assert client.post('/communities/number-theory/compose', data=unbound, follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            topic_id = db.execute("SELECT id FROM topics WHERE intent_id='binding-discard'").fetchone()[0]
            assert db.execute('SELECT COUNT(*) FROM public_catalog_discussions_l184 WHERE topic_id=?', (topic_id,)).fetchone()[0] == 0


def test_bound_contribution_in_both_browser_viewports(guarded_site, public_upstream, monkeypatch):
    import json
    import os
    from pathlib import Path
    import socket
    import subprocess
    import threading
    import time
    import pytest
    import uvicorn
    if not Path(r'C:\Python313\python.exe').exists() or not Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe').exists():
        pytest.skip('local browser fixture is unavailable')
    wrapped, index = guarded_site
    upstream, _, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with sqlite3.connect(index) as db:
        db.execute("UPDATE communities SET topic_premod=1 WHERE slug='number-theory'")
    with TestClient(app, base_url='https://campus.example.edu'):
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
        server = uvicorn.Server(uvicorn.Config(
            proxy, log_level='error', lifespan='off', ws='none',
            loop='asyncio:SelectorEventLoop' if os.name == 'nt' else 'auto',
            timeout_graceful_shutdown=5))
        worker = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and worker.is_alive() and time.monotonic() < deadline:
                threading.Event().wait(.05)
            assert server.started
            script = Path(__file__).resolve().parents[1] / 'docs/tuesday-demo/catalog-binding-browser.py'
            result = subprocess.run([r'C:\Python313\python.exe', str(script), base, str(index)], capture_output=True,
                                    text=True, encoding='utf-8', timeout=80, env={**os.environ, 'PYTHONUTF8':'1'})
            assert result.returncode == 0, result.stderr
            assert [row['width'] for row in json.loads(result.stdout)] == [1100, 390]
        finally:
            server.should_exit = True
            worker.join(timeout=15)
            listener.close()
            assert not worker.is_alive()
