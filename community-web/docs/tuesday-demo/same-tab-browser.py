"""Same-tab account switch and history on an isolated HTTPS copy."""
import json
import os
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

BASE = os.environ['GUARDED_JOURNEY_BASE']
PASSWORD = os.environ['GUARDED_JOURNEY_PASSWORD']
UID = 'op-2026-001622'


def login(page, handle):
    page.goto(BASE + '/login')
    page.locator('input[name=email]').fill(handle + '@example.invalid')
    page.locator('input[name=password]').fill(PASSWORD)
    page.get_by_role('button', name='登录', exact=True).click()
    page.wait_for_url(BASE + '/account')


def main():
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(ignore_https_errors=True, viewport={'width': width, 'height': 844}, locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            page = context.new_page()
            page.set_default_timeout(20000)
            login(page, 'journey-reviewer')
            original = page.goto(BASE + '/problems/' + UID)
            assert original.status == 200
            title = page.locator('.problem-header h1').inner_text().strip()
            assert title and len(title) > 8
            page.goto(BASE + '/account')
            page.get_by_role('button', name='退出这一台设备').click()
            login(page, 'journey-member')
            direct = page.request.get(BASE + '/problems/' + UID)
            api = page.request.get(BASE + '/api/v1/problems/' + UID)
            history = []
            for _ in range(7):
                response = page.go_back(wait_until='domcontentloaded')
                if response is None:
                    break
                body = page.locator('body').inner_text()
                history.append({'path': urlsplit(page.url).path, 'status': response.status,
                                'candidate_title_visible': title in body})
                if urlsplit(page.url).path == '/problems/' + UID:
                    break
            results.append({'width': width, 'member_direct_status': direct.status, 'member_api_status': api.status,
                            'direct_contains_candidate': title in direct.text(), 'history': history})
            context.close()
        browser.close()
    print(json.dumps({'widths': results}, ensure_ascii=False))


if __name__ == '__main__':
    main()
