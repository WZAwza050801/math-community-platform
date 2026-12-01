"""Check the isolated v4 demo without publishing content or printing credentials."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from playwright.sync_api import sync_playwright

BASE = 'https://127.0.0.4:18968'
UID = 'op-2026-001622'
DEMO = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v4'
PASSWORD = json.loads((DEMO / 'local-credentials.json').read_text(encoding='utf-8'))['password']


def browser_login(page, handle):
    page.goto(BASE + '/login')
    page.locator('input[name=email]').fill(handle + '@example.invalid')
    page.locator('input[name=password]').fill(PASSWORD)
    page.get_by_role('button', name='登录', exact=True).click()
    page.wait_for_url(BASE + '/account')


def browser_logout(page):
    page.goto(BASE + '/account')
    page.get_by_role('button', name='退出这一台设备').click()


def recheck(page, authorized):
    page.bring_to_front()
    with page.expect_response(lambda response: ('/api/v1/me' in response.url if authorized
                                                  else '/api/v1/research-page-access?' in response.url)):
        page.evaluate("window.dispatchEvent(new Event('focus'))")


def main():
    result = {'api': {}, 'browser': []}
    with httpx.Client(base_url=BASE, verify=str(DEMO / 'localhost-cert.pem'), trust_env=False, timeout=30) as client:
        assert client.get('/health/live').status_code == 200
        assert client.get('/api/v1/problems/' + UID).status_code == 401
        for role in ('reviewer', 'reader', 'staff'):
            login = client.post('/api/v1/auth/login', json={'email': f'demo-{role}@example.invalid',
                                                            'password': PASSWORD})
            assert login.status_code == 200
            cookie = login.headers.get('set-cookie', '').lower()
            assert all(attr in cookie for attr in ('secure', 'httponly', 'samesite=lax'))
            candidate = client.get('/api/v1/problems/' + UID)
            assert candidate.status_code == (200 if role == 'reviewer' else 404)
            assert 'no-store' in candidate.headers.get('cache-control', '')
            discussion = client.get('/api/v1/discussions/2')
            assert discussion.status_code == 200
            assert bool(discussion.json()['problemUids']) == (role == 'reviewer')
            if role == 'reviewer':
                closure = client.get('/account/closure')
                export = client.get('/account/export')
                assert closure.status_code == 200 and '所有状态的帖子、楼层、附件' in closure.text
                assert export.status_code == 200 and 'name="includeAttachments"' in export.text
                assert 'no-store' in closure.headers.get('cache-control', '')
                assert 'no-store' in export.headers.get('cache-control', '')
                result['updated_account_pages'] = 'passed'
            if role == 'staff':
                assert client.get('/staff/topics').status_code == 200
            assert client.post('/api/v1/auth/logout').status_code == 200
            result['api'][role] = 'passed'
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(ignore_https_errors=True, viewport={'width': width, 'height': 844}, locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.4' else route.abort())
            page = context.new_page()
            page.set_default_timeout(20000)
            browser_login(page, 'demo-reviewer')
            assert page.goto(BASE + '/internal/editorial/' + UID).status == 200
            page.locator('#research-recheck-status').wait_for(state='hidden')
            page.locator('#review-body').fill('演示验证：尚未提交')
            other = context.new_page()
            other.set_default_timeout(20000)
            browser_logout(other)
            browser_login(other, 'demo-reader')
            assert other.request.get(BASE + '/api/v1/problems/' + UID).status == 404
            recheck(page, False)
            page.get_by_text('内容暂不可用，请核对账号权限后重试。', exact=True).wait_for()
            assert not page.locator('#review-body').is_visible()
            browser_logout(other)
            browser_login(other, 'demo-author')
            recheck(page, True)
            page.get_by_text('内容暂不可用，请核对账号权限后重试。', exact=True).wait_for()
            assert not page.locator('#review-body').is_visible()
            browser_logout(other)
            browser_login(other, 'demo-reviewer')
            recheck(page, True)
            page.locator('#research-recheck-status').wait_for(state='hidden')
            assert page.locator('#review-body').input_value() == '演示验证：尚未提交'
            browser_logout(other)
            context.close()
            result['browser'].append({'width': width, 'member_hidden': True,
                                      'other_reviewer_hidden': True, 'draft_preserved': True})
        browser.close()
    (DEMO / 'acceptance-v4.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
