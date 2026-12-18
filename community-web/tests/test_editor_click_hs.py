"""Isolated HS browser regression; no application imports, credentials or database.

Run with pytest and Playwright installed, e.g.:
  python -m pytest tests/test_editor_click_hs.py -q
Uses installed Chrome (HS_CLICK_BROWSER may override its executable).
Optional HS_CLICK_EVIDENCE writes synthetic event traces to a JSON file.
"""
import json
import os
import re
import hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

import pytest
from jinja2 import Environment, FileSystemLoader

# 浏览器回归依赖额外的 playwright 运行时；缺失时跳过本模块，
# 避免整轮 pytest 在收集阶段中断。
pytest.importorskip('playwright', reason='需要 playwright 才能跑浏览器回归')
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "site_app" / "static"
TEMPLATES = ROOT / "site_app" / "templates"


@pytest.fixture(scope="module")
def synthetic_server():
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True)
    draft = env.get_template("editor_draft.html").render()
    upload = env.get_template("image_upload.html").render(imageCsrf="synthetic")
    math = env.get_template("formula_live.html").render()
    draft, upload, math = (re.sub(r"<script\b[^>]*>.*?</script>", "", part, flags=re.S) for part in (draft, upload, math))
    posts = []
    allowed = {"site.css", "editor-workspace.css", "editor-draft.js", "file-upload.js", "formula-live.js", "math-keyboard.js"}
    draft_script = Path(os.environ.get("HS_CLICK_DRAFT_SCRIPT", STATIC / "editor-draft.js")).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path.startswith("/static/") and path.removeprefix("/static/") in allowed:
                name = path.removeprefix("/static/")
                self.send_response(200)
                self.send_header("Content-Type", "text/css" if name.endswith("css") else "text/javascript")
                self.end_headers()
                self.wfile.write(draft_script if name == "editor-draft.js" else (STATIC / name).read_bytes())
                return
            if path != "/fixture":
                self.send_error(404)
                return
            workspace = "workspace=1" in urlsplit(self.path).query
            forms = []
            for kind in ("topic", "reply", "quote"):
                action = "/communities/synthetic/compose" if kind == "topic" else "/discussions/9001/reply"
                extra = '<input name="title" required value="Synthetic topic">' if kind == "topic" else ""
                if kind == "quote":
                    extra += '<input type="hidden" name="postNumber" value="2"><textarea name="excerpt">Synthetic quote</textarea>'
                forms.append(f'''<form id="{kind}" class="stack {'editor-form' if workspace else ''}" method="post" action="{action}" data-editor-draft data-draft-owner="hs-synthetic">
                  <input type="hidden" name="intentId" value="synthetic-{kind}">{extra}
                  <button type="button" data-math-keyboard-open hidden>Math</button>
                  <label data-editor-source>Body<textarea name="sourceMarkdown" required></textarea></label>
                  {math}{upload}{draft}<div class="editor-submit"><button type="submit" data-submit>Publish {kind}</button></div>
                </form>''')
            html = '''<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/static/site.css"></head>
              <body><main class="wrap">''' + "".join(forms) + '''</main>
              <script src="/static/formula-live.js" defer></script>
              <script src="/static/math-keyboard.js" defer></script>
              <script src="/static/file-upload.js" defer></script>
              <script src="/static/editor-draft.js" defer></script><script>
              window.hsTrace = [];
              window.hsState = (form, type, target) => {
                const button = form.querySelector('[data-submit]');
                const draft = form.querySelector('.editor-draft');
                return {form: form.id, type, target, height: draft.getBoundingClientRect().height,
                  submitY: button.getBoundingClientRect().y,
                  hit: window.hsPoint ? document.elementFromPoint(...window.hsPoint)?.outerHTML.slice(0, 100) : null};
              };
              for (const type of ['pointerdown','pointerup','pointercancel','change','blur','click','invalid','submit']) {
                document.addEventListener(type, event => {
                  const form = event.target.closest('form');
                  if (!form) return;
                  const target = event.target.matches('[data-submit]') ? 'submit-button' : event.target.name || event.target.tagName;
                  window.hsTrace.push({...hsState(form, type, target), pointerId: event.pointerId,
                    primary: event.isPrimary, prevented: event.defaultPrevented});
                  if (type === 'change' || type === 'submit') queueMicrotask(() =>
                    hsTrace.push({...hsState(form, type + ':after', target), prevented: event.defaultPrevented}));
                }, true);
              }
              </script></body></html>'''
            if workspace:
                html = html.replace('</head>', '<link rel="stylesheet" href="/static/editor-workspace.css"></head>').replace('class="wrap"', 'class="editor-page"')
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            posts.append({"path": self.path, "body": self.rfile.read(length).decode("utf-8")})
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/fixture", posts
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            executable_path=os.environ.get("HS_CLICK_BROWSER", r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            headless=True,
        )
        yield instance
        instance.close()


@pytest.fixture(scope="module")
def evidence():
    rows = []
    yield rows
    if os.environ.get("HS_CLICK_EVIDENCE"):
        source = Path(os.environ.get("HS_CLICK_DRAFT_SCRIPT", STATIC / "editor-draft.js")).read_bytes()
        report = {"draft_script_sha256": hashlib.sha256(source).hexdigest(), "cases": rows}
        Path(os.environ["HS_CLICK_EVIDENCE"]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def open_page(browser, synthetic_server, width, kind="reply", seeded=True, layout="classic"):
    url, _ = synthetic_server
    if layout == "workspace":
        url += "?workspace=1"
    context = browser.new_context(viewport={"width": width, "height": 844})
    if seeded:
        # Storage belongs only to this fresh browser context.
        context.add_init_script("""(() => {
          const kind = KIND;
          const action = kind === 'topic' ? '/communities/synthetic/compose' : '/discussions/9001/reply';
          const fields = {sourceMarkdown:'synthetic previous draft', intentId:'synthetic-' + kind,
            attachmentId:'', attachmentIdsJson:'[]', pendingAttachmentJson:'[]', mathScratch:''};
          if (kind === 'topic') fields.title = 'Synthetic topic';
          if (kind === 'quote') fields.excerpt = 'Synthetic quote';
          const key = 'community-editor-v1:' + JSON.stringify([['user','hs-synthetic'], action, kind === 'quote' ? '2' : '']);
          const raw = JSON.stringify({fields, unconfirmed:[], updatedAt:1});
          localStorage.setItem(key, raw);
          localStorage.setItem(key + ':snapshot:synthetic-previous-tab', raw);
        })();""".replace("KIND", json.dumps(kind)))
    page = context.new_page()
    if seeded:
        fixed_time = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
        # Let the clock advance between install and pause without overshooting the target.
        page.clock.install(time=fixed_time - timedelta(minutes=1))
        page.clock.pause_at(fixed_time)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.locator(f"#{kind} [data-submit]").wait_for()
    return context, page, errors


def point_at_submit(page, kind):
    button = page.locator(f"#{kind} [data-submit]")
    button.scroll_into_view_if_needed()
    box = button.bounding_box()
    point = [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2]
    page.evaluate("point => window.hsPoint = point", point)
    page.mouse.move(*point)
    return point


@pytest.mark.parametrize("layout", ["classic", "workspace"])
@pytest.mark.parametrize("width", [1100, 390])
@pytest.mark.parametrize("kind", ["topic", "reply", "quote"])
def test_pointer_release_keeps_native_submit_target(browser, synthetic_server, evidence, width, kind, layout):
    context, page, errors = open_page(browser, synthetic_server, width, kind, layout=layout)
    _, posts = synthetic_server
    before = len(posts)
    form = page.locator(f"#{kind}")
    source = form.locator('[name="sourceMarkdown"]')
    assert source.input_value() == "synthetic previous draft"
    assert form.locator("[data-draft-others]").is_hidden()
    source.fill("synthetic changed body")
    point_at_submit(page, kind)
    page.mouse.down()
    page.clock.run_for(220)  # Real debounce expires while the pointer remains down.
    during = page.evaluate("kind => hsState(document.getElementById(kind), 'held', '')", kind)
    page.mouse.up()
    page.clock.resume()  # Native click/HTTP and its next-task cleanup now run normally.
    page.wait_for_timeout(200)
    trace = page.evaluate("hsTrace")
    result = {"case": "pointer-debounce", "layout": layout, "width": width, "kind": kind, "held": during,
              "posts": len(posts) - before, "trace": trace}
    evidence.append(result)
    assert not errors, errors
    assert len(posts) - before == 1, json.dumps(result, ensure_ascii=False)
    down = next(row for row in trace if row["form"] == kind and row["type"] == "pointerdown")
    up = next(row for row in trace if row["form"] == kind and row["type"] == "pointerup")
    assert down["target"] == up["target"] == "submit-button"
    assert down["height"] == during["height"] == up["height"]
    assert any(row["type"] == "change" for row in trace)
    assert any(row["type"] == "blur" for row in trace)
    assert form.locator(".editor-draft").evaluate("el => !el.style.height && !el.style.overflow"), form.locator(".editor-draft").get_attribute("style")
    assert form.locator("[data-draft-others]").is_visible()
    saved = page.evaluate("Object.values(localStorage).map(raw => JSON.parse(raw))")
    assert any(any(item['fields']['sourceMarkdown'] == 'synthetic changed body' for item in draft.get('unconfirmed', [])) for draft in saved)
    context.close()


@pytest.mark.parametrize("case", ["required", "pending-file", "invalid-file", "math-decline", "math-accept", "keyboard", "pointercancel", "window-blur", "storage-error", "other-form"])
def test_native_guards_and_release(browser, synthetic_server, evidence, case):
    context, page, errors = open_page(browser, synthetic_server, 390, seeded=False)
    _, posts = synthetic_server
    before = len(posts)
    kind = "topic" if case == "other-form" else "reply"
    form = page.locator(f"#{kind}")
    source = form.locator('[name="sourceMarkdown"]')
    if case != "required":
        source.fill("synthetic guard body")
    if case in ("pending-file", "invalid-file", "math-decline", "math-accept"):
        field, value = {
            "pending-file": ("pendingAttachmentJson", json.dumps([{"name": "synthetic.txt", "size": 1, "intent": "file-" + "a" * 32}])),
            "invalid-file": ("attachmentIdsJson", "invalid"),
            "math-decline": ("mathScratch", "x+1"),
            "math-accept": ("mathScratch", "x+1"),
        }[case]
        form.locator(f'[name="{field}"]').evaluate("(el, value) => { el.value=value; el.dispatchEvent(new Event('change', {bubbles:true})); }", value)
    dialogs = []
    def on_dialog(dialog):
        dialogs.append(dialog.message)
        dialog.accept() if case == "math-accept" else dialog.dismiss()
    page.on("dialog", on_dialog)
    if case == "storage-error":
        page.evaluate("() => { Storage.prototype.setItem = () => { throw new Error('synthetic quota'); }; }")
    point_at_submit(page, kind)
    if case == "keyboard":
        form.locator("[data-submit]").focus()
        page.keyboard.press("Enter")
    else:
        page.mouse.down()
        if case == "pointercancel":
            form.locator("[data-submit]").dispatch_event("pointercancel", {"pointerId": 1})
        elif case == "window-blur":
            page.evaluate("window.dispatchEvent(new Event('blur'))")
        elif case == "other-form":
            page.locator('#reply [name="sourceMarkdown"]').evaluate("el => {el.value='synthetic second form'; el.dispatchEvent(new Event('input',{bubbles:true}));}")
            assert page.locator("#reply [data-draft-discard]").is_visible()
            assert page.locator("#reply .editor-draft").evaluate("el => !el.style.height")
        page.mouse.up()
    page.wait_for_timeout(200)
    trace = page.evaluate("hsTrace")
    count = len(posts) - before
    evidence.append({"case": case, "posts": count, "dialogs": dialogs, "trace": trace})
    blocked = case in ("required", "pending-file", "invalid-file", "math-decline", "storage-error")
    assert count == (0 if blocked else 1), (case, count, trace)
    if case == "required":
        assert any(row["type"] == "invalid" for row in trace)
        assert not any(row["type"] == "submit" for row in trace)
    if case in ("math-decline", "math-accept", "storage-error"):
        assert len(dialogs) == 1
    if case == "storage-error":
        assert "无法保存" in form.locator("[data-draft-status]").inner_text()
    assert form.locator(".editor-draft").evaluate("el => !el.style.height && !el.style.overflow")
    assert not errors, errors
    context.close()


@pytest.mark.parametrize("pointer_type", ["touch", "pen"])
def test_pointer_identity_cancel_and_inline_style_restore(browser, synthetic_server, pointer_type):
    context, page, errors = open_page(browser, synthetic_server, 390, seeded=False)
    form = page.locator("#topic")
    box = form.locator(".editor-draft")
    button = form.locator("[data-submit]")
    box.evaluate("el => {el.style.cssText = 'height: 90px !important; overflow: visible !important; box-sizing: content-box';}")
    previous = box.get_attribute("style")
    height = box.bounding_box()["height"]
    button.dispatch_event("pointerdown", {"pointerId": 7, "pointerType": pointer_type, "isPrimary": True, "button": 0})
    form.locator("[data-draft-status]").evaluate("el => el.textContent = 'Synthetic expanded warning '.repeat(40)")
    assert box.bounding_box()["height"] == height
    button.dispatch_event("pointerup", {"pointerId": 8, "pointerType": pointer_type})
    page.wait_for_timeout(30)
    assert box.evaluate("el => el.style.overflow") == "hidden"
    button.dispatch_event("pointercancel", {"pointerId": 7, "pointerType": pointer_type})
    page.wait_for_timeout(30)
    assert box.get_attribute("style") == previous
    assert not errors, errors
    context.close()
