"""HU browser regression using a generated PDF and an isolated loopback server.

HU_MEDIA_EVIDENCE optionally writes synthetic traces; HU_MEDIA_BROWSER may
select an installed Chromium executable. No application database is used.
"""
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

import pytest
from jinja2 import Environment, FileSystemLoader

# 浏览器回归依赖额外的 playwright 运行时；缺失时跳过本模块，
# 避免整轮 pytest 在收集阶段中断。
pytest.importorskip('playwright', reason='需要 playwright 才能跑浏览器回归')
from playwright.sync_api import expect, sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'site_app' / 'static'


def synthetic_pdf():
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R 5 0 R 7 0 R] /Count 3 >>']
    for number in range(1, 4):
        stream = f'BT /F1 18 Tf 30 250 Td (Synthetic page {number}) Tj ET'.encode()
        objects.extend([
            f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 320] /Resources << /Font << /F1 9 0 R >> >> /Contents {number * 2 + 2} 0 R >>'.encode(),
            b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
        ])
    objects.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    result = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(result)
    result.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        result.extend(f'{offset:010d} 00000 n \n'.encode())
    result.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(result)


@pytest.fixture(scope='module')
def synthetic_server():
    env = Environment(loader=FileSystemLoader(ROOT / 'site_app' / 'templates'), autoescape=True)
    html = env.get_template('pdf_preview.html').render(
        pdf_path='/api/v1/attachments/hu-synthetic/content', pdf_name='HU synthetic.pdf').encode()
    pdf = synthetic_pdf()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/fixture':
                content, mime = html, 'text/html; charset=utf-8'
            elif path == '/api/v1/attachments/hu-synthetic/content':
                content, mime = pdf, 'application/pdf'
            elif path in ('/static/pdf-preview.js', '/static/pdf-preview.css') or path.startswith('/static/vendor/pdfjs/6.5.438/'):
                target = (STATIC / path.removeprefix('/static/')).resolve()
                if not target.is_relative_to(STATIC.resolve()) or not target.is_file():
                    self.send_error(404)
                    return
                content = target.read_bytes()
                mime = 'text/javascript' if target.suffix == '.js' else 'text/css' if target.suffix == '.css' else 'application/octet-stream'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(content)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/fixture'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()


@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            executable_path=os.environ.get('HU_MEDIA_BROWSER', r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
            headless=True)
        try:
            yield instance
        finally:
            instance.close()


@pytest.fixture(scope='module')
def evidence():
    rows = []
    yield rows
    if os.environ.get('HU_MEDIA_EVIDENCE'):
        report = {'pdf_script_sha256': hashlib.sha256((STATIC / 'pdf-preview.js').read_bytes()).hexdigest(),
                  'fixture': 'generated three-page PDF; real bundled PDF.js and Chrome; injected HTTP/canvas faults',
                  'cases': rows}
        Path(os.environ['HU_MEDIA_EVIDENCE']).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


@pytest.mark.parametrize('recovery', ['retry', 'focus'])
@pytest.mark.parametrize('width', [1100, 390])
@pytest.mark.parametrize('direction', ['next', 'previous'])
@pytest.mark.parametrize('failure', ['permission_503', 'render', 'permission_403'])
def test_retry_preserves_failed_page(browser, synthetic_server, evidence, width, direction, failure, recovery):
    context = browser.new_context(viewport={'width': width, 'height': 844})
    permissions = []
    state = {'status': 200}
    external = []
    errors = []

    def route_request(route):
        request = route.request
        if not request.url.startswith(synthetic_server.removesuffix('/fixture') + '/'):
            external.append(request.url)
            route.abort()
        elif urlsplit(request.url).path == '/fixture' and not request.is_navigation_request():
            permissions.append(state['status'])
            route.fulfill(status=state['status'], content_type='text/html', body='synthetic permission probe')
        else:
            route.continue_()

    context.route('**/*', route_request)
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    label = page.locator('[data-pdf-page]')
    retry = page.get_by_role('button', name='重试', exact=True)
    try:
        page.goto(synthetic_server)
        expect(label).to_have_text('第 1 / 3 页')
        if direction == 'previous':
            page.get_by_role('button', name='下一页', exact=True).click()
            expect(label).to_have_text('第 2 / 3 页')
            page.get_by_role('button', name='下一页', exact=True).click()
            expect(label).to_have_text('第 3 / 3 页')
        if failure == 'render':
            page.evaluate('''() => {
              const original = HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext = function(...args) {
                HTMLCanvasElement.prototype.getContext = original;
                throw new Error('HU synthetic one-shot canvas failure');
              };
            }''')
        else:
            state['status'] = 503 if failure == 'permission_503' else 403
        page.get_by_role('button', name='下一页' if direction == 'next' else '上一页', exact=True).click()
        expect(retry).to_be_visible()
        expect(label).to_have_text(f'第 {1 if direction == "next" else 3} / 3 页')
        assert page.locator('[data-pdf-canvas]').evaluate('(node) => node.width') == 0
        expect(page.locator('[data-pdf-text-layer]')).to_be_empty()
        if failure != 'render':
            expect(page.locator('.filename')).to_be_hidden()
        if failure == 'permission_403':
            count = len(permissions)
            retry.click()
            expect(page.locator('[data-pdf-status]')).to_have_text('附件已不可访问，请返回原讨论核对。')
            expect(retry).to_be_visible()
            assert len(permissions) == count + 1
            assert page.locator('[data-pdf-canvas]').evaluate('(node) => node.width') == 0
        state['status'] = 200
        count = len(permissions)
        if recovery == 'retry':
            retry.click()
        else:
            page.evaluate("window.dispatchEvent(new Event('focus'))")
        expect(label).to_have_text('第 2 / 3 页')
        expect(retry).to_be_hidden()
        assert len(permissions) == count + 1
        expect(page.locator('[data-pdf-text-layer]')).to_contain_text('Synthetic page 2')
        assert page.locator('[data-pdf-canvas]').evaluate('(node) => node.width') > 0
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.get_by_role('button', name='下一页', exact=True).click()
        expect(label).to_have_text('第 3 / 3 页')
        expect(page.get_by_role('button', name='下一页', exact=True)).to_be_disabled()
        assert external == []
        assert errors == []
        evidence.append({'width': width, 'direction': direction, 'failure': failure, 'recovery': recovery,
                         'permission_statuses': permissions, 'recovered_page': 2,
                         'continued_page': 3, 'external_requests': external, 'page_errors': errors})
    finally:
        context.close()


@pytest.mark.parametrize('width', [1100, 390])
def test_focus_during_pending_page_keeps_target(browser, synthetic_server, evidence, width):
    context = browser.new_context(viewport={'width': width, 'height': 844})
    context.add_init_script('''(() => {
      const originalFetch = window.fetch;
      window.huHoldPermission = false;
      window.huPermissionCount = 0;
      window.fetch = async (...args) => {
        const response = await originalFetch(...args);
        window.huPermissionCount += 1;
        if (window.huHoldPermission) {
          window.huHoldPermission = false;
          await new Promise(resolve => { window.huReleasePermission = resolve; });
        }
        return response;
      };
    })();''')
    external = []

    def local_only(route):
        if route.request.url.startswith(synthetic_server.removesuffix('/fixture') + '/'):
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()

    context.route('**/*', local_only)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.goto(synthetic_server)
        expect(page.locator('[data-pdf-page]')).to_have_text('第 1 / 3 页')
        count = page.evaluate('window.huPermissionCount')
        page.evaluate('window.huHoldPermission = true')
        page.get_by_role('button', name='下一页', exact=True).click()
        page.wait_for_function("typeof window.huReleasePermission === 'function'")
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        expect(page.locator('.filename')).to_be_hidden()
        assert page.locator('[data-pdf-canvas]').evaluate('(node) => node.width') == 0
        expect(page.locator('[data-pdf-text-layer]')).to_be_empty()
        page.evaluate('window.huReleasePermission()')
        expect(page.locator('[data-pdf-page]')).to_have_text('第 2 / 3 页')
        expect(page.locator('[data-pdf-text-layer]')).to_contain_text('Synthetic page 2')
        assert page.evaluate('window.huPermissionCount') == count + 2
        expect(page.locator('[data-pdf-retry]')).to_be_hidden()
        assert external == []
        assert errors == []
        evidence.append({'width': width, 'scenario': 'focus with held permission response',
                         'additional_permission_requests': 2, 'recovered_page': 2,
                         'external_requests': external, 'page_errors': errors})
    finally:
        context.close()
