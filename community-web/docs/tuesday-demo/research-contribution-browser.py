"""Isolated synthetic-data Chrome check; leaves the database and screenshots for audit."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / 'docs' / 'tuesday-demo'
RUN = Path(os.environ['RESEARCH_CONTRIBUTION_RUN'])
RUN.mkdir(parents=True, exist_ok=False)
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    PORT = listener.getsockname()[1]
BASE = f'http://127.0.0.1:{PORT}'
env = {**os.environ, 'SITE_ENV': 'test', 'COMMUNITY_DB': str(RUN / 'site.sqlite'),
       'DEMO_FIXTURES': '1', 'SESSION_SECRET': 'isolated-browser-check', 'PUBLIC_ORIGIN': BASE}
server = subprocess.Popen([str(ROOT / '.venv' / 'Scripts' / 'python.exe'), '-m', 'uvicorn',
                           'site_app.main:app', '--host', '127.0.0.1', '--port', str(PORT)],
                          cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
try:
    for _ in range(100):
        if server.poll() is not None:
            raise RuntimeError('isolated server exited')
        try:
            with urllib.request.urlopen(BASE + '/health/live', timeout=1) as response:
                if response.status == 200:
                    break
        except OSError:
            time.sleep(.1)
    else:
        raise RuntimeError('isolated server did not start')
    records = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(BASE + '/login')
            page.locator('input[name=email]').fill('lin.an@campus.example')
            page.locator('input[name=password]').fill('fixture-password')
            page.get_by_role('button', name='登录', exact=True).click()
            page.wait_for_url(BASE + '/account')
            page.goto(BASE + '/communities/number-theory/compose')
            page.locator('input[name=title]').fill('研究分类浏览器验收')
            page.locator('textarea[name=sourceMarkdown]').fill('中文草稿：先写出局部结果。')
            page.get_by_role('link', name='局部结果', exact=True).click()
            assert page.locator('input[name=researchContributionKind]').input_value() == 'partial_result'
            assert page.locator('textarea[name=sourceMarkdown]').input_value() == '中文草稿：先写出局部结果。'
            page.reload()
            assert page.locator('input[name=researchContributionKind]').input_value() == 'partial_result'
            assert page.locator('textarea[name=sourceMarkdown]').input_value() == '中文草稿：先写出局部结果。'
            page.get_by_role('link', name='反例', exact=True).click()
            assert page.locator('input[name=researchContributionKind]').input_value() == 'counterexample'
            assert page.locator('textarea[name=sourceMarkdown]').input_value() == '中文草稿：先写出局部结果。'
            image = EVIDENCE / f'research-contribution-{width}-v2.png'
            if image.exists():
                raise RuntimeError('evidence already exists')
            page.screenshot(path=str(image), full_page=False)
            assert not errors, errors
            records.append({'width': width, 'draft_switch_and_reload': 'passed', 'page_errors': errors,
                            'screenshot': image.name})
            context.close()
        browser.close()
    (RUN / 'result.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(records, ensure_ascii=False))
finally:
    server.terminate()
    server.wait(timeout=10)
