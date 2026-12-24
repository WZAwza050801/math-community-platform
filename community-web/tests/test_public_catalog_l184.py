"""Isolated bridge tests: a fake upstream only represents the public API contract."""
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from test_research_role_boundary_l184 import guarded_site  # noqa: F401


@pytest.fixture
def public_upstream(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        active = True
        malformed = False
        missing_cache = False
        redirect = False
        oversized = False
        compressed = False
        changed = False
        partial = False
        normalized_text = '公开整理'
        normalized_latex = 'x^2'
        requests = []

        def log_message(self, *_args):
            pass

        def do_GET(self):
            self.__class__.requests.append((self.path, self.headers.get('Cookie'), self.headers.get('Authorization')))
            path = urlsplit(self.path).path
            if path in ('/__test/withdraw', '/__test/reset', '/__test/change'):
                if path.endswith('/reset'):
                    self.__class__.active, self.__class__.changed = True, False
                elif path.endswith('/withdraw'):
                    self.__class__.active = False
                else:
                    self.__class__.changed = True
                self.send_response(204)
                self.end_headers()
                return
            if self.redirect:
                self.send_response(302)
                self.send_header('Location', 'https://example.invalid/steal')
                self.end_headers()
                return
            summary = {'problem_id': 'OP-1', 'reviewed_version': 2, 'title': '公开合成题',
                       'one_sentence': '公开摘要', 'primary_domain': 'geometry', 'open_status': 'status_uncertain',
                       'private_note': 'PRIVATE-EXTRA-MARKER'}
            if self.malformed:
                body, status = {'items': 'invalid'}, 200
            elif path == '/api/public/cards':
                domain = parse_qs(urlsplit(self.path).query).get('domain', [''])[0]
                found = self.active and domain in ('', 'geometry')
                body, status = {'items': [summary] if found else [], 'page': 1, 'page_size': 20,
                                'total': int(found)}, 200
            elif path == '/api/public/cards/OP-1' and self.active:
                body, status = {'problem_id': 'OP-1', 'reviewed_version': 2,
                    'identity': {'title': '公开合成题' if not self.changed else '同版本变化'}, 'statements': {
                        'original': {'text': '公开原文 \\(x^2\\)'},
                        'normalized': {'text': self.normalized_text, 'latex': self.normalized_latex}, 'reader_summary': {'one_sentence': '公开摘要'}},
                    'classification': {'primary_domain': 'geometry'},
                    'provenance': {'source_urls': ['https://example.invalid/article', 'javascript:alert(1)']},
                    'open_status': {'status': 'partially_resolved' if self.partial else 'status_uncertain'},
                    'private_note': 'PRIVATE-EXTRA-MARKER'}, 200
            else:
                body, status = {'detail': 'unavailable'}, 404
            content = b' ' * (1024 * 1024 + 1) if self.oversized else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            if self.compressed:
                self.send_header('Content-Encoding', 'gzip')
            if not self.missing_cache:
                self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    cert, key = tmp_path / 'catalog-cert.pem', tmp_path / 'catalog-key.pem'
    wrong_cert, wrong_key = tmp_path / 'wrong-cert.pem', tmp_path / 'wrong-key.pem'
    for cert_file, key_file in ((cert, key), (wrong_cert, wrong_key)):
        subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe', 'req', '-x509', '-newkey', 'rsa:2048',
                        '-nodes', '-days', '1', '-keyout', str(key_file), '-out', str(cert_file),
                        '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1'],
                       check=True, capture_output=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, Handler, cert, wrong_cert
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_public_catalog_disabled_by_default(guarded_site, monkeypatch):
    wrapped, _ = guarded_site
    monkeypatch.delenv('PUBLIC_RESEARCH_EXPERIMENT', raising=False)
    monkeypatch.delenv('PUBLIC_RESEARCH_PORT', raising=False)
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        assert client.get('/api/v1/published-problems').status_code == 404
        assert client.get('/published-problems').status_code == 404


def test_public_catalog_cannot_enable_in_production(guarded_site, public_upstream, monkeypatch):
    from site_app.config import Settings
    wrapped, _ = guarded_site
    upstream, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    settings = wrapped.app.state.settings
    app = create_app(Settings('production', settings.db_path, False, 'a' * 40, 'https://campus.example.edu'))
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        assert client.get('/api/v1/published-problems').status_code == 404
        assert handler.requests == []


def test_public_catalog_refuses_missing_tls_trust(guarded_site, public_upstream, monkeypatch):
    wrapped, _ = guarded_site
    upstream, handler, _, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.delenv('PUBLIC_RESEARCH_CA_FILE', raising=False)
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        assert client.get('/api/v1/published-problems').status_code == 404
        assert handler.requests == []


def test_public_catalog_rejects_untrusted_peer_certificate(guarded_site, public_upstream, monkeypatch):
    wrapped, _ = guarded_site
    upstream, handler, _, wrong_cert = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(wrong_cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        assert client.get('/api/v1/published-problems').status_code == 503
        assert handler.requests == []


def test_public_catalog_rejects_certificate_for_wrong_ip(guarded_site, tmp_path, monkeypatch):
    wrapped, _ = guarded_site
    cert, key = tmp_path / 'other-ip-cert.pem', tmp_path / 'other-ip-key.pem'
    subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe', 'req', '-x509', '-newkey', 'rsa:2048',
                    '-nodes', '-days', '1', '-keyout', str(key), '-out', str(cert),
                    '-subj', '/CN=127.0.0.2', '-addext', 'subjectAltName=IP:127.0.0.2'],
                   check=True, capture_output=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
        monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(server.server_port))
        monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
        app = create_app(wrapped.app.state.settings)
        app.state.internal_archive = True
        app.state.research_access_mode = 'campus'
        with TestClient(app, base_url='https://campus.example.edu') as client:
            client.cookies.set('session', 'member-session')
            assert client.get('/api/v1/published-problems').status_code == 503
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()


def test_member_reads_only_public_projection_and_withdrawal(guarded_site, public_upstream, monkeypatch):
    wrapped, _ = guarded_site
    server, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(server.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        listing = client.get('/api/v1/published-problems', params={'q': '合成'})
        assert listing.status_code == 200 and listing.json()['items'][0]['title'] == '公开合成题'
        assert 'PRIVATE-EXTRA-MARKER' not in listing.text
        assert 'no-store' in listing.headers.get('cache-control', '')
        assert client.get('/api/v1/published-problems', params={'domain': 'geometry'}).json()['total'] == 1
        assert client.get('/api/v1/published-problems', params={'domain': 'number-theory'}).json()['total'] == 0
        assert client.get('/api/v1/published-problems', params={'domain': 'not-a-domain'}).status_code == 422
        detail = client.get('/api/v1/published-problems/OP-1')
        assert detail.status_code == 200 and detail.json()['identity']['title'] == '公开合成题'
        assert 'PRIVATE-EXTRA-MARKER' not in detail.text and 'javascript:' not in detail.text
        page = client.get('/published-problems/OP-1')
        assert page.status_code == 200 and '公开原文' in page.text and '状态待核对' in page.text and 'PRIVATE-EXTRA-MARKER' not in page.text
        handler.partial = True
        partial = client.get('/published-problems/OP-1')
        assert partial.status_code == 200 and '不能据此推断问题整体已解决' in partial.text
        handler.partial = False
        assert client.get('/api/v1/problems/p-private').status_code == 404
        assert all(cookie is None and auth is None for _, cookie, auth in handler.requests)
        handler.active = False
        assert client.get('/api/v1/published-problems/OP-1').status_code == 404
        assert client.get('/api/v1/published-problems').json()['items'] == []
        missing_page = client.get('/published-problems/OP-1')
        assert missing_page.status_code == 404 and '可能已撤下' in missing_page.text
        assert 'no-store' in missing_page.headers.get('cache-control', '')
        handler.malformed = True
        assert client.get('/api/v1/published-problems').status_code == 503
        unavailable_page = client.get('/published-problems')
        assert unavailable_page.status_code == 503 and '问题目录暂不可用' in unavailable_page.text
        handler.malformed = False
        handler.missing_cache = True
        assert client.get('/api/v1/published-problems').status_code == 503
        handler.missing_cache = False
        handler.redirect = True
        assert client.get('/api/v1/published-problems').status_code == 503
        handler.redirect = False
        handler.oversized = True
        assert client.get('/api/v1/published-problems').status_code == 503
        handler.oversized = False
        handler.compressed = True
        assert client.get('/api/v1/published-problems').status_code == 503
        assert client.get('/api/v1/published-problems/invalid%20id').status_code == 404


@pytest.mark.skipif(not Path(r'C:\Python313\python.exe').exists()
                    or not Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe').exists(),
                    reason='local browser fixture is unavailable')
def test_public_catalog_browser_in_both_viewports(guarded_site, public_upstream, monkeypatch, tmp_path):
    import uvicorn

    wrapped, _ = guarded_site
    upstream, handler, cert, _ = public_upstream
    handler.normalized_text = '设 x^2 为整数'
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'

    # This proxy uses lifespan='off'; prepare the experimental table as the
    # real application lifespan does before serving requests.
    from contextlib import closing
    from site_app.db import connect
    from site_app.public_catalog_links_l184 import initialize
    with closing(connect(app.state.settings.db_path)) as conn:
        initialize(conn)
        conn.commit()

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
        script = Path(__file__).resolve().parents[1] / 'docs/tuesday-demo/public-catalog-browser.py'
        out_path, err_path = tmp_path / 'public-catalog.stdout', tmp_path / 'public-catalog.stderr'
        with out_path.open('w', encoding='utf-8') as out, err_path.open('w', encoding='utf-8') as err:
            process = subprocess.Popen([r'C:\Python313\python.exe', str(script), base, str(upstream.server_port)],
                                       stdout=out, stderr=err, env={**os.environ, 'PYTHONUTF8': '1'})
            try:
                returncode = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
                process.wait(timeout=15)
                stdout = out_path.read_text(encoding='utf-8')
                stderr = err_path.read_text(encoding='utf-8')
                raise AssertionError(f'Public catalog browser timed out after 60s; stdout={stdout!r}; stderr={stderr!r}') from None
        stdout = out_path.read_text(encoding='utf-8')
        stderr = err_path.read_text(encoding='utf-8')
        assert returncode == 0, stderr
        result_data = json.loads(stdout)
        assert [item['width'] for item in result_data] == [1100, 390]
        assert all(item['formula_rendered'] and item['no_horizontal_overflow'] for item in result_data)
    finally:
        server.should_exit = True
        worker.join(timeout=15)
        listener.close()
        assert not worker.is_alive()

@pytest.mark.parametrize(('statement','latex','expected'), [
    ('设 x 为整数','x',True),
    ('代码 `$$x$$`','x',True),
    (r'转义 \\(x\\)', 'x', True),
    ('说明 $x + y$','x',True),
    ('```\n$$x$$\n```','x',True),
    ('$$ x $$','x',False),
    (r'设 \(x\) 为整数','x',False),
    (r'设 \[x\] 为整数','x',False),
    ('设 $x$ 为整数','x',False),
    ('金额 $100，设 x 为整数','x',True),
    ('','x',False),
    ('只有文字','',False),
])
def test_public_statement_separate_formula_detection(statement, latex, expected):
    from site_app.public_catalog_l184 import _needs_separate_formula
    assert _needs_separate_formula(statement, latex) is expected


def test_public_page_renders_distinct_formula_but_not_duplicate(guarded_site, public_upstream, monkeypatch):
    wrapped, _ = guarded_site
    server, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(server.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        handler.normalized_text, handler.normalized_latex = '设 x 为整数', 'x'
        result = client.get('/published-problems/OP-1')
        assert result.status_code == 200
        assert '<div class="problem-prose" data-problem-math>$$x$$</div>' in result.text
        handler.normalized_text = r'设 \(x\) 为整数'
        result = client.get('/published-problems/OP-1')
        assert result.status_code == 200
        assert '<div class="problem-prose" data-problem-math>$$x$$</div>' not in result.text
        assert '查看 LaTeX 源码' in result.text
