"""Isolated Chrome test for author's history and same-browser account switch."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / 'docs' / 'tuesday-demo'
RUN = Path(os.environ['TOPIC_HISTORY_RUN'])
RUN.mkdir(parents=True, exist_ok=False)
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    PORT = listener.getsockname()[1]
BASE = f'http://127.0.0.1:{PORT}'
env = {**os.environ, 'SITE_ENV': 'test', 'COMMUNITY_DB': str(RUN / 'site.sqlite'),
       'DEMO_FIXTURES': '1', 'SESSION_SECRET': 'isolated-history-browser-check', 'PUBLIC_ORIGIN': BASE}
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
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
            api = p.request.new_context()
            def token(email):
                response = api.post(BASE + '/api/v1/auth/login', data={'email': email, 'password': 'fixture-password'})
                assert response.ok
                return {'Authorization': 'Bearer ' + response.json()['token']}
            author = token('lin.an@campus.example')
            staff = token('s1@campus.example')
            payload = {'communityId': 'number-theory', 'title': f'浏览器历史 {width}',
                       'sourceMarkdown': '本人未公开旧稿', 'intentId': f'history-browser-create-{width}'}
            response = api.post(BASE + '/api/v1/discussions', headers=author, data=payload)
            assert response.ok
            topic_id = response.json()['topicId']
            response = api.post(BASE + f'/api/v1/staff/topics/{topic_id}/decision', headers=staff,
                                data={'action': 'return', 'reason': '补充条件', 'expectedVersion': 1,
                                      'intentId': f'history-browser-return-{width}'})
            assert response.ok
            response = api.post(BASE + f'/api/v1/discussions/{topic_id}/revisions', headers=author,
                                data={'sourceMarkdown': '本人补充条件后的稿件', 'expectedVersion': response.json()['version'],
                                      'intentId': f'history-browser-revise-{width}'})
            assert response.ok
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(BASE + '/login')
            page.locator('input[name=email]').fill('lin.an@campus.example')
            page.locator('input[name=password]').fill('fixture-password')
            page.get_by_role('button', name='登录', exact=True).click()
            page.wait_for_url(BASE + '/account')
            page.goto(BASE + f'/account/topics/{topic_id}/history')
            expect(page.get_by_text('本人未公开旧稿')).to_be_visible()
            expect(page.get_by_text('本人补充条件后的稿件')).to_be_visible()
            image = EVIDENCE / f'topic-history-{width}-v1.png'
            if image.exists():
                raise RuntimeError('evidence already exists')
            page.screenshot(path=str(image), full_page=False)
            other = context.new_page()
            other.goto(BASE + '/login')
            other.locator('input[name=email]').fill('qiao.bei@outside.example')
            other.locator('input[name=password]').fill('fixture-password')
            other.get_by_role('button', name='登录', exact=True).click()
            other.wait_for_url(BASE + '/account')
            page.bring_to_front()
            expect(page.locator('[data-private-owner]')).to_be_hidden(timeout=10000)
            expect(page.locator('[data-private-session-message]')).to_contain_text('账号已变化', timeout=10000)
            response = page.goto(BASE + f'/account/topics/{topic_id}/history')
            assert response.status == 404 and '本人未公开旧稿' not in page.content()
            assert not errors, errors
            results.append({'width': width, 'own_history': 'passed', 'account_switch': 'passed',
                            'page_errors': errors, 'screenshot': image.name})
            api.dispose()
            context.close()
        browser.close()
    (RUN / 'result.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False))
finally:
    server.terminate()
    server.wait(timeout=10)
