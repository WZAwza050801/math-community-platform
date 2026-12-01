"""Check the dedicated local HTTPS demo; never print passwords or session tokens."""
import json
import os
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

BASE = 'https://127.0.0.2:18966'
UID = 'op-2026-001622'
DEMO = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v1'


def main():
    password = json.loads((DEMO / 'local-credentials.json').read_text(encoding='utf-8'))['password']
    observations = {}
    with httpx.Client(base_url=BASE, verify=str(DEMO / 'localhost-cert.pem'), trust_env=False, timeout=30) as guest:
        assert guest.get('/health/live').status_code == 200
        assert guest.get('/api/v1/problems/' + UID).status_code == 401
        observations['guest_denied'] = True
    for role in ('reviewer', 'reader', 'staff'):
        with httpx.Client(base_url=BASE, verify=str(DEMO / 'localhost-cert.pem'), trust_env=False, timeout=30) as client:
            try:
                login = client.post('/api/v1/auth/login', json={'email': f'demo-{role}@example.invalid',
                                                                'password': password})
                assert login.status_code == 200
                cookie = login.headers.get('set-cookie', '').lower()
                assert 'secure' in cookie and 'httponly' in cookie and 'samesite=lax' in cookie
                response = client.get('/api/v1/problems/' + UID)
                assert response.status_code == (200 if role == 'reviewer' else 404)
                assert 'no-store' in response.headers.get('cache-control', '')
                discussion = client.get('/api/v1/discussions/2')
                assert discussion.status_code == 200
                assert bool(discussion.json()['problemUids']) == (role == 'reviewer')
                if role == 'staff':
                    assert client.get('/staff/topics').status_code == 200
                observations[role] = {'expected_candidate_access': True, 'discussion_available': True}
            finally:
                assert client.post('/api/v1/auth/logout').status_code == 200
                assert client.get('/api/v1/problems/' + UID).status_code == 401
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                                             headless=True)
        context = browser.new_context(ignore_https_errors=True, viewport={'width': 1100, 'height': 844})
        context.add_cookies([{'name': 'session', 'value': 'synthetic-old-origin-cookie',
                              'url': 'https://127.0.0.1:18965'}])
        page = context.new_page()
        try:
            page.goto(BASE + '/login')
            page.locator('input[name=email]').fill('demo-reviewer@example.invalid')
            page.locator('input[name=password]').fill(password)
            page.get_by_role('button', name='登录', exact=True).click()
            page.wait_for_url(BASE + '/account')
            page.goto(BASE + '/problems/' + UID)
            page.locator(f'a[href="/internal/editorial/{UID}"]').first.wait_for()
            cookies = context.cookies()
            assert any(item['name'] == 'session' and item['domain'] == '127.0.0.1'
                       and item['value'] == 'synthetic-old-origin-cookie' for item in cookies)
            assert any(item['name'] == 'session' and item['domain'] == '127.0.0.2' and item['secure']
                       and item['httpOnly'] for item in cookies)
            observations['browser_login_and_problem_page'] = True
            observations['old_origin_cookie_preserved'] = True
        finally:
            assert context.request.post(BASE + '/api/v1/auth/logout').status == 200
            context.close()
            browser.close()
    print(json.dumps(observations, ensure_ascii=False))


if __name__ == '__main__':
    main()
