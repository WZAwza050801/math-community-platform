"""Start a discussion from the isolated public catalog without changing the editor."""
import re
import sqlite3
from html import unescape

from fastapi.testclient import TestClient
from site_app.main import create_app
from test_public_catalog_l184 import guarded_site, public_upstream  # noqa: F401


def test_start_discussion_review_and_manual_link(guarded_site, public_upstream, monkeypatch):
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
        page = client.get('/published-problems/OP-1')
        assert '发起讨论' in page.text and '审核' in page.text
        assert 'href="/communities/number-theory/compose?publishedProblem=OP-1' in page.text
        compose = client.get('/communities/number-theory/compose?researchContributionKind=subquestion')
        assert compose.status_code == 200
        intent = unescape(re.search(r'name="intentId" value="([^"]+)"', compose.text).group(1))
        response = client.post('/communities/number-theory/compose', data={
            'writeCsrf': 'member-csrf', 'intentId': intent, 'title': '合成子问题',
            'sourceMarkdown': '这是合成讨论正文。', 'researchContributionKind': 'subquestion',
            'problemUid': '', 'attachmentIdsJson': '[]'}, follow_redirects=False)
        assert response.status_code == 303
        with sqlite3.connect(index) as db:
            topic_id, state = db.execute("SELECT id,state FROM topics WHERE intent_id=?", (intent,)).fetchone()
        assert state == 'pending'
        snapshot = client.get('/api/v1/published-problems/OP-1').json()
        payload = {'csrf': 'member-csrf', 'topicId': str(topic_id), 'projectionHash': snapshot['projectionHash']}
        assert client.post('/published-problems/OP-1/discussion-links', data=payload).status_code == 404
        client.cookies.set('session', 'staff-session')
        decision = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers={'X-CSRF-Token': 'staff-csrf'},
                               json={'action': 'approve', 'reason': '合成审核', 'expectedVersion': 1,
                                     'intentId': 'catalog-compose-review'})
        assert decision.status_code == 200, decision.text
        client.cookies.set('session', 'member-session')
        assert client.post('/published-problems/OP-1/discussion-links', data=payload, follow_redirects=False).status_code == 303
        assert any(item['topicId'] == topic_id for item in client.get('/api/v1/published-problems/OP-1').json()['discussions'])
        handler.active = False
        assert client.get('/published-problems/OP-1').status_code == 404


def test_catalog_compose_browser(guarded_site, public_upstream, monkeypatch, tmp_path):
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
        server = uvicorn.Server(uvicorn.Config(proxy, log_level='error', lifespan='off', ws='none'))
        worker = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and worker.is_alive() and time.monotonic() < deadline:
                threading.Event().wait(.05)
            assert server.started
            script = Path(__file__).resolve().parents[1] / 'docs/tuesday-demo/catalog-compose-browser.py'
            out_path, err_path = tmp_path / 'catalog-compose.stdout', tmp_path / 'catalog-compose.stderr'
            with out_path.open('w', encoding='utf-8') as out, err_path.open('w', encoding='utf-8') as err:
                process = subprocess.Popen([r'C:\Python313\python.exe', str(script), base, str(index)],
                                           stdout=out, stderr=err, env={**os.environ, 'PYTHONUTF8': '1'})
                try:
                    returncode = process.wait(timeout=80)
                except subprocess.TimeoutExpired:
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
                    process.wait(timeout=15)
                    stdout = out_path.read_text(encoding='utf-8')
                    stderr = err_path.read_text(encoding='utf-8')
                    raise AssertionError(f'Catalog compose browser timed out after 80s; stdout={stdout!r}; stderr={stderr!r}') from None
            stdout = out_path.read_text(encoding='utf-8')
            stderr = err_path.read_text(encoding='utf-8')
            assert returncode == 0, stderr
            assert [row['width'] for row in json.loads(stdout)] == [1100, 390]
        finally:
            server.should_exit = True
            worker.join(timeout=15)
            listener.close()
            assert not worker.is_alive()
