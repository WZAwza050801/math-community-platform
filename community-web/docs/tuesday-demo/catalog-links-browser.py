"""Exercise author-owned public discussion links in a synthetic browser."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main(base):
    evidence = os.environ.get('CATALOG_LINKS_EVIDENCE')
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            context.add_cookies([{'name': 'session', 'value': 'member-session', 'url': base}])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + '/published-problems/OP-1')
            page.get_by_role('heading', name='公开合成题').wait_for()
            page.get_by_label('本人已公开讨论的编号').fill('102')
            page.get_by_role('button', name='关联讨论', exact=True).click()
            page.locator('a[href="/discussions/102"]').wait_for(state='visible')
            assert '由讨论作者关联' in page.locator('main').inner_text()
            size = page.evaluate('({view: document.documentElement.clientWidth, page: document.documentElement.scrollWidth})')
            assert size['page'] <= size['view']
            if evidence:
                path = Path(evidence) / f'catalog-links-{width}.png'
                if path.exists():
                    raise RuntimeError('Evidence file already exists')
                page.screenshot(path=str(path), full_page=True)
            page.locator('a[href="/discussions/102"]').click()
            page.wait_for_url('**/discussions/102')
            assert not errors
            results.append({'width': width, 'own_link_created': True, 'discussion_opened': True,
                            'no_horizontal_overflow': True, 'page_errors': errors})
            context.close()
        browser.close()
    print(json.dumps(results, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1])
