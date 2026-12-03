import os
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from jinja2 import Environment, FileSystemLoader

@pytest.fixture
def client(tmp_path, monkeypatch):
    from site_app.main import create_app

    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'preview-position.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'preview-position-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


@pytest.mark.parametrize('url', [
    '/discussions/102/reply', '/discussions/102/reply?postNumber=3', '/communities/number-theory/compose',
])
def test_preview_appears_in_editor_before_attachment_list(client, url):
    response = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    client.cookies.clear()
    page = client.get(url, headers={'Authorization': 'Bearer ' + response.json()['token']})
    assert page.status_code == 200
    markup = page.text
    assert markup.index('data-editor-source') < markup.index('data-preview-output') < markup.index('data-image-upload')
    assert 'data-preview-toggle' in markup and 'name="sourceMarkdown"' in markup
    assert 'data-editor-workspace' in markup
    assert 'aria-controls="editor-rendered-preview"' in markup
    assert 'id="editor-rendered-preview"' in markup
    assert '正文以源码保存' in markup


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'site_app' / 'static'
TEMPLATES = ROOT / 'site_app' / 'templates'


@pytest.mark.parametrize('scenario', [
    'normal-media', 'dropped-media', 'stale-media', 'next-frame', 'composition', 'stale-response',
])
def test_resize_state_recovery_without_browser(scenario):
    """Run the actual script with deterministic DOM/events, without a browser/service.

    Missing/stale media notifications and delayed width are injected failures;
    they are not a diagnosis of the observed live-page failure.
    """
    result = subprocess.run(['node', '-e', r'''
      const assert = require('node:assert/strict');
      const fs = require('node:fs');
      const vm = require('node:vm');
      const scenario = process.argv[2];
      const timers = new Map(), frames = new Map(), calls = [];
      let sequence = 0;
      function element(extra = {}) {
        const listeners = new Map();
        return Object.assign({hidden: false, attributes: {},
          addEventListener(type, fn) {
            if (!listeners.has(type)) listeners.set(type, []);
            listeners.get(type).push(fn);
          },
          emit(type, event = {}) { for (const fn of listeners.get(type) || []) fn(event); },
          setAttribute(name, value) { this.attributes[name] = value; },
        }, extra);
      }
      const input = element({value: '文'.repeat(70), selectionStart: 4, selectionEnd: 12,
        selectionDirection: 'backward'});
      const source = element(), toggle = element(), status = element();
      const workspace = {dataset: {}};
      const output = element({innerHTML: '', replaceChildren() { this.innerHTML = ''; },
        querySelectorAll() { return []; }});
      const fields = {
        'textarea[name="sourceMarkdown"]': input, '[data-preview-toggle]': toggle,
        '[data-editor-source]': source, '[data-editor-workspace]': workspace,
      };
      const form = {elements: {}, querySelector(key) { return fields[key] || null; },
        querySelectorAll() { return []; }};
      const region = element({closest() { return form; }, querySelector(key) {
        return key === '[data-preview-output]' ? output : status;
      }});
      const window = element({innerWidth: 1440});
      const media = element();
      let cachedWide = true;
      Object.defineProperty(media, 'matches', {get() {
        return scenario === 'stale-media' ? cachedWide : window.innerWidth >= 960;
      }});
      window.matchMedia = () => media;
      const document = {activeElement: input, querySelectorAll() { return [region]; }};
      vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), {
        window, document, AbortController,
        setTimeout(fn) { const id = ++sequence; timers.set(id, fn); return id; },
        clearTimeout(id) { timers.delete(id); },
        requestAnimationFrame(fn) { const id = ++sequence; frames.set(id, fn); return id; },
        cancelAnimationFrame(id) { frames.delete(id); },
        fetch(url, options) { return new Promise((resolve, reject) => calls.push({
          source: JSON.parse(options.body).sourceMarkdown, signal: options.signal,
          succeed(html) { resolve({ok: true, json: async () => ({html})}); },
          fail() { reject(new Error('synthetic failure')); },
        })); },
      });
      const snapshot = () => [input.value, input.selectionStart, input.selectionEnd,
        input.selectionDirection, document.activeElement];
      const original = snapshot();
      function frame() {
        const pending = [...frames.values()]; frames.clear(); pending.forEach(fn => fn());
      }
      function elapse() {
        const pending = [...timers.values()]; timers.clear(); pending.forEach(fn => fn());
      }
      function resize(width) {
        const crossed = (window.innerWidth >= 960) !== (width >= 960);
        window.innerWidth = width;
        // Both events may arrive together; same-breakpoint resizes only emit resize.
        const returning = width >= 960;
        if (crossed && !(returning && scenario === 'dropped-media')) {
          if (!(returning && scenario === 'stale-media')) cachedWide = returning;
          media.emit('change', {matches: returning});
        }
        window.emit('resize'); frame();
      }
      function narrow() {
        assert.equal(workspace.dataset.editorLayout, 'source');
        assert.equal(region.hidden, true); assert.equal(output.hidden, true);
        assert.equal(source.hidden, false);
      }
      function desktop() {
        assert.equal(workspace.dataset.editorLayout, 'split');
        assert.equal(region.hidden, false); assert.equal(source.hidden, false);
        assert.deepEqual(snapshot(), original);
      }
      async function settle() { for (let i = 0; i < 8; i++) await Promise.resolve(); }
      (async () => {
        elapse(); assert.equal(calls.length, 1);
        calls[0].succeed('<p>初始预览</p>'); await settle(); desktop();
        assert.equal(output.hidden, false);
        resize(390); narrow();
        if (scenario === 'composition') {
          input.emit('compositionstart');
          resize(1440); desktop();
          elapse(); assert.equal(calls.length, 1);
          assert.ok(status.textContent.includes('组合结束'));
          // Same-breakpoint events must neither request nor alter the source.
          for (let i = 0; i < 4; i++) resize(1400 + i);
          elapse(); assert.equal(calls.length, 1);
          input.emit('compositionend'); elapse(); assert.equal(calls.length, 2);
        } else if (scenario === 'next-frame') {
          // First notification still sees the old width; the next frame sees 1440.
          window.emit('resize');
          window.innerWidth = 1440;
          frame(); desktop(); elapse(); assert.equal(calls.length, 2);
        } else if (scenario === 'stale-response') {
          resize(1440); desktop(); elapse(); assert.equal(calls.length, 2);
          resize(390); narrow();
          assert.equal(calls[1].signal.aborted, true);
          // The intercepted promise deliberately ignores abort.
          calls[1].succeed('<p>过期响应</p>'); await settle(); narrow();
          assert.ok(!output.innerHTML.includes('过期响应'));
          resize(1440); desktop(); elapse(); assert.equal(calls.length, 3);
          calls[2].fail(); await settle(); desktop();
          assert.ok(status.textContent.includes('暂时无法'));
          assert.equal(output.hidden, true);
          console.log(scenario + ': passed'); return;
        } else {
          resize(1440); desktop();
          // Region recovers before the pending request is even sent.
          assert.equal(calls.length, 1);
          elapse(); assert.equal(calls.length, 2);
        }
        assert.equal(calls[1].source, input.value);
        // Resize storms inside desktop must preserve the in-flight request.
        for (let i = 0; i < 4; i++) resize(1400 + i);
        elapse(); assert.equal(calls.length, 2);
        assert.equal(calls[1].signal.aborted, false);
        calls[1].succeed('<p>恢复预览</p>'); await settle(); desktop();
        assert.equal(output.hidden, false); assert.equal(output.innerHTML, '<p>恢复预览</p>');
        console.log(scenario + ': passed');
      })().catch(error => { console.error(error); process.exitCode = 1; });
    ''', str(STATIC / 'content-preview.js'), scenario], capture_output=True, text=True,
        encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert scenario + ': passed' in result.stdout


@pytest.fixture(scope='module')
def workspace_browser():
    playwright = pytest.importorskip('playwright.sync_api')
    with playwright.sync_playwright() as runtime:
        browser = runtime.chromium.launch(
            executable_path=os.environ.get('HX_EDITOR_BROWSER', r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
            headless=True,
        )
        yield browser
        browser.close()


@pytest.fixture
def workspace_page(workspace_browser):
    """Actual editor fragments/scripts; fresh browser storage, no running app or DB.

    Preview promises deliberately ignore abort so stale-response tests exercise the
    generation guard as well as checking that AbortController is signalled.
    """
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)
    compose = (TEMPLATES / 'compose.html').read_text(encoding='utf-8')
    workspace = re.search(r'<div class="editor-workspace".*?</div>\s*(?=<p class="meta" id="editor-source-help")', compose, re.S).group()
    workspace = env.from_string(workspace).render(body='')
    fragments = [env.get_template(name).render() for name in ('editor_math.html', 'formula_live.html', 'editor_draft.html')]
    toolbar, math, draft = [re.sub(r'<script\b[^>]*>.*?</script>', '', part, flags=re.S) for part in fragments]
    html = '''<!doctype html><html><head><meta charset="utf-8">
      <link rel="stylesheet" href="/static/site.css">
      <link rel="stylesheet" href="/static/editor-workspace.css">
      <script>
      window.previewCalls = [];
      const nativeFetch = window.fetch.bind(window);
      window.fetch = (url, options) => {
        if (url !== '/api/v1/content/preview') return nativeFetch(url, options);
        return new Promise((resolve, reject) => previewCalls.push({
          source: JSON.parse(options.body).sourceMarkdown, signal: options.signal,
          succeed: html => resolve({ok: true, json: async () => ({html})}),
          fail: () => reject(new Error('synthetic preview failure'))
        }));
      };
      </script></head><body><main class="wrap editor-page">
      <form class="stack editor-form" method="post" action="/discussions/9001/reply" data-editor-draft data-draft-owner="hx-synthetic">
      <input type="hidden" name="intentId" value="hx-synthetic-intent">
      <input type="hidden" name="writeCsrf" value="hx-synthetic-csrf">
      <input type="hidden" name="attachmentIdsJson" value="[]">
      ''' + toolbar + workspace + math + draft + '''
      <div class="editor-submit"><button type="submit">发表回复</button></div></form></main>
      <script src="/static/content-preview.js"></script>
      <script src="/static/editor-source-model.js"></script>
      <script src="/static/editor-visual.js"></script>
      <script src="/static/editor-math.js"></script>
      <script src="/static/math-keyboard.js"></script>
      <script src="/static/editor-draft.js"></script></body></html>'''
    context = workspace_browser.new_context(viewport={'width': 1100, 'height': 844})
    page = context.new_page()
    posts, errors = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def route_request(route):
        path = urlsplit(route.request.url).path
        if path == '/fixture':
            route.fulfill(content_type='text/html', body=html)
        elif path.startswith('/static/'):
            name = path.removeprefix('/static/')
            assert name in {'site.css', 'editor-workspace.css', 'editor-source-model.js', 'editor-visual.js', 'editor-math.js', 'content-preview.js', 'math-keyboard.js', 'editor-draft.js'}
            route.fulfill(content_type='text/css' if name.endswith('.css') else 'text/javascript', body=(STATIC / name).read_bytes())
        elif path == '/discussions/9001/reply' and route.request.method == 'POST':
            posts.append(parse_qs(route.request.post_data, keep_blank_values=True))
            route.fulfill(status=204)
        else:
            route.fulfill(status=404)

    page.route('https://hx-editor.invalid/**', route_request)
    page.goto('https://hx-editor.invalid/fixture')
    yield page, posts
    context.close()
    assert errors == []


def _wait_calls(page, count):
    page.wait_for_function('(count) => previewCalls.length === count', arg=count)


def _preview(page, index, html='<p>渲染内容</p>'):
    page.evaluate('([index, html]) => previewCalls[index].succeed(html)', [index, html])
    page.wait_for_function('() => document.querySelector("[data-preview-output]").getAttribute("aria-busy") === "false"')


def test_desktop_debounces_and_preserves_source_focus_and_selection(workspace_page):
    page, _ = workspace_page
    source = page.locator('[name=sourceMarkdown]')
    source.fill('初稿')
    page.wait_for_timeout(100)
    source.fill('第二稿')
    page.wait_for_timeout(100)
    source.fill('中文 **原文**\n\n$ x + 1 $')
    assert page.evaluate('previewCalls.length') == 0
    source.evaluate('(input) => input.setSelectionRange(3, 7, "backward")')
    before = source.evaluate('(input) => [input.value, input.selectionStart, input.selectionEnd, input.selectionDirection]')
    _wait_calls(page, 1)
    assert page.evaluate('previewCalls[0].source') == before[0]
    _preview(page, 0, '<p>中文 <strong>原文</strong></p>')
    assert page.locator('[data-editor-workspace]').get_attribute('data-editor-layout') == 'split'
    assert source.is_visible() and page.locator('[data-preview-output]').is_visible()
    assert source.evaluate('(input) => [input.value, input.selectionStart, input.selectionEnd, input.selectionDirection]') == before
    assert source.evaluate('(input) => document.activeElement === input')
    boxes = page.locator('[data-editor-workspace]').evaluate('''workspace => {
      const a = workspace.querySelector('[data-editor-source]').getBoundingClientRect();
      const b = workspace.querySelector('[data-content-preview]').getBoundingClientRect();
      return {separate: a.right <= b.left, aligned: Math.abs(a.top - b.top) < 1,
        overflow: document.documentElement.scrollWidth > innerWidth};
    }''')
    assert boxes == {'separate': True, 'aligned': True, 'overflow': False}
    source.evaluate('input => { input.style.height = "650px"; }')
    assert page.locator('[data-editor-workspace]').evaluate('''workspace => {
      const input = workspace.querySelector('textarea').getBoundingClientRect();
      const area = workspace.getBoundingClientRect();
      const submit = document.querySelector('.editor-submit').getBoundingClientRect();
      return input.bottom <= area.bottom && area.bottom <= submit.top;
    }''')


def test_composition_cancels_inflight_and_waits_for_committed_input(workspace_page):
    page, _ = workspace_page
    source = page.locator('[name=sourceMarkdown]')
    source.fill('旧正文')
    _wait_calls(page, 1)
    source.dispatch_event('compositionstart')
    source.evaluate('''input => {
      input.value = '中文组合中';
      input.dispatchEvent(new InputEvent('input', {bubbles: true, isComposing: true}));
    }''')
    page.wait_for_timeout(550)
    assert page.evaluate('previewCalls.length') == 1
    assert page.evaluate('previewCalls[0].signal.aborted')
    page.evaluate('previewCalls[0].succeed("<p>不应显示的旧稿</p>")')
    assert '不应显示' not in page.locator('[data-preview-output]').inner_text()
    source.dispatch_event('compositionend')
    source.dispatch_event('input', {'isComposing': False})
    _wait_calls(page, 2)
    assert page.evaluate('previewCalls[1].source') == '中文组合中'
    _preview(page, 1, '<p>中文组合中</p>')
    page.wait_for_timeout(550)
    assert page.evaluate('previewCalls.length') == 2
    assert source.input_value() == '中文组合中'


def test_stale_response_failure_and_empty_source_never_replace_current_text(workspace_page):
    page, _ = workspace_page
    source = page.locator('[name=sourceMarkdown]')
    source.fill('旧稿')
    _wait_calls(page, 1)
    source.fill('新稿')
    page.evaluate('previewCalls[0].succeed("<p>旧稿</p>")')
    assert not page.locator('[data-preview-output]').is_visible()
    _wait_calls(page, 2)
    page.evaluate('previewCalls[1].fail()')
    page.wait_for_function('() => document.querySelector("[data-preview-status]").textContent.includes("暂时无法")')
    assert source.is_visible() and source.input_value() == '新稿'
    page.locator('[data-preview-toggle]').click()
    _wait_calls(page, 3)
    _preview(page, 2, '<p>新稿</p>')
    assert not source.is_visible()
    page.locator('[data-preview-toggle]').click()
    _wait_calls(page, 4)
    source.fill('')
    page.evaluate('previewCalls[3].succeed("<p>已清空前的稿件</p>")')
    page.wait_for_timeout(550)
    assert page.evaluate('previewCalls.length') == 4
    assert source.is_visible() and source.input_value() == ''
    assert page.locator('[data-preview-output]').inner_html() == ''


def test_desktop_to_narrow_hides_preview_region_and_keeps_source(workspace_page):
    from playwright.sync_api import expect

    page, _ = workspace_page
    page.set_viewport_size({'width': 1440, 'height': 900})
    page.reload()
    source = page.locator('[name=sourceMarkdown]')
    region = page.get_by_role('region', name='正文渲染预览', include_hidden=True)
    output = page.locator('[data-preview-output]')
    toggle = page.locator('[data-preview-toggle]')
    raw = '缩放后保留 **中文**  \n\n$ x + 1 $ 与 `code`'
    source.fill(raw)
    _wait_calls(page, 1)
    _preview(page, 0, '<p>桌面实时预览</p>')
    expect(source).to_be_visible()
    expect(region).to_be_visible()
    expect(output).to_be_visible()

    page.set_viewport_size({'width': 390, 'height': 844})
    # CSS must hide the region even before matchMedia's change callback runs.
    assert not region.is_visible()
    expect(page.locator('[data-editor-workspace]')).to_have_attribute('data-editor-layout', 'source')
    expect(source).to_be_visible()
    expect(region).to_be_hidden()
    expect(region).to_have_attribute('hidden', '')
    expect(output).to_be_hidden()
    expect(toggle).to_have_attribute('aria-pressed', 'false')
    assert source.input_value() == raw

    toggle.click()
    _wait_calls(page, 2)
    _preview(page, 1, '<p>窄屏整篇预览</p>')
    expect(source).to_be_hidden()
    expect(region).to_be_visible()
    expect(output).to_be_visible()
    expect(toggle).to_have_attribute('aria-pressed', 'true')
    toggle.click()
    expect(source).to_be_visible()
    expect(region).to_be_hidden()
    expect(toggle).to_have_attribute('aria-pressed', 'false')
    assert source.input_value() == raw

    # Returning to desktop must reveal the region even while waiting for output.
    page.set_viewport_size({'width': 1440, 'height': 900})
    expect(page.locator('[data-editor-workspace]')).to_have_attribute('data-editor-layout', 'split')
    expect(region).to_be_visible()
    _wait_calls(page, 3)
    _preview(page, 2, '<p>恢复桌面预览</p>')
    expect(source).to_be_visible()
    expect(output).to_be_visible()
    assert source.input_value() == raw


@pytest.mark.parametrize('width', [390, 959])
def test_narrow_toggle_and_resize_preserve_source_and_math_scratch(workspace_page, width):
    page, _ = workspace_page
    page.set_viewport_size({'width': width, 'height': 640})
    source = page.locator('[name=sourceMarkdown]')
    raw = '原文  \n\n`$code$` 与 \\(x+1\\)'
    source.fill(raw)
    page.evaluate('''() => {
      const scratch = document.querySelector('[name=mathScratch]');
      scratch.value = 'x^2+1';
      scratch.dispatchEvent(new Event('change', {bubbles: true}));
    }''')
    page.wait_for_timeout(550)
    assert page.evaluate('previewCalls.length') == 0
    assert page.locator('[data-editor-workspace]').get_attribute('data-editor-layout') == 'source'
    page.locator('[data-preview-toggle]').click()
    _wait_calls(page, 1)
    _preview(page, 0)
    assert not source.is_visible()
    assert page.locator('[data-editor-history=undo]').is_disabled()
    assert page.locator('[data-math-keyboard-open]').is_disabled()
    page.locator('[data-preview-toggle]').click()
    assert source.is_visible() and source.input_value() == raw
    assert page.locator('[data-editor-history=undo]').is_enabled()
    assert page.locator('[name=mathScratch]').input_value() == 'x^2+1'
    page.set_viewport_size({'width': 1100, 'height': 844})
    _wait_calls(page, 2)
    _preview(page, 1, '<pre>' + ('long-formula-' * 100) + '</pre>')
    assert source.is_visible() and page.locator('[data-preview-output]').is_visible()
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    page.set_viewport_size({'width': width, 'height': 640})
    assert source.is_visible()
    assert not page.locator('[data-preview-output]').is_visible()
    assert source.input_value() == raw
    assert page.locator('[name=mathScratch]').input_value() == 'x^2+1'
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')


def test_live_preview_keeps_undo_drafts_attachments_and_native_submit(workspace_page):
    page, posts = workspace_page
    source = page.locator('[name=sourceMarkdown]')
    source.fill('待格式正文')
    source.evaluate('input => input.select()')
    page.locator('[data-math-template=bold]').click()
    assert source.input_value() == '**待格式正文**'
    _wait_calls(page, 1)
    _preview(page, 0, '<p><strong>待格式正文</strong></p>')
    page.locator('[data-editor-history=undo]').click()
    assert source.input_value() == '待格式正文'
    page.locator('[data-editor-history=redo]').click()
    assert source.input_value() == '**待格式正文**'
    file_id = 'file-' + 'a' * 32
    page.evaluate('''id => {
      const attachments = document.querySelector('[name=attachmentIdsJson]');
      attachments.value = JSON.stringify([{id, mediaType: 'application/pdf'}]);
      attachments.dispatchEvent(new Event('change', {bubbles: true}));
    }''', file_id)
    _wait_calls(page, 2)
    _preview(page, 1, f'<a href="/api/v1/attachments/{file_id}/content">PDF</a>')
    assert page.locator('[data-preview-output] a').get_attribute('href') == '/pdf-preview/draft/' + file_id
    assert page.locator('[data-preview-output] a').get_attribute('rel') == 'noopener noreferrer'
    assert source.input_value() == '**待格式正文**'
    saved = page.evaluate('''() => Object.keys(localStorage).filter(key => key.endsWith(':current-tab') === false)
      .map(key => JSON.parse(localStorage.getItem(key))).filter(value => value?.fields?.sourceMarkdown === '**待格式正文**').length''')
    assert saved >= 1
    page.reload()
    _wait_calls(page, 1)
    _preview(page, 0)
    assert source.input_value() == '**待格式正文**'
    # A real pointer click activates the native form; only its synthetic POST is intercepted.
    page.get_by_role('button', name='发表回复', exact=True).click()
    page.wait_for_function('() => document.querySelector("[data-draft-status]").textContent.includes("提交结果未确认")')
    page.wait_for_timeout(100)
    assert len(posts) == 1
    assert posts[0]['sourceMarkdown'] == ['**待格式正文**']
    assert posts[0]['intentId'] == ['hx-synthetic-intent']
    assert posts[0]['writeCsrf'] == ['hx-synthetic-csrf']
    assert 'mathScratch' not in posts[0]
