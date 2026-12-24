"""Exercise author-owned public discussion links in a synthetic browser."""
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main(base):
    evidence = os.environ.get('CATALOG_BACKLINKS_PAGINATION_EVIDENCE')
    results = []
    started = time.monotonic()

    def log(stage, **fields):
        detail = ' '.join(f'{key}={value}' for key, value in fields.items())
        print(f'stage={stage} elapsed={time.monotonic() - started:.3f}' + (f' {detail}' if detail else ''),
              file=sys.stderr, flush=True)

    log('main-start')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        log('browser-ready')
        try:
            for width in (1100, 390):
                log('width-start', width=width)
                context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
                try:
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
                        path = Path(evidence) / f'catalog-backlinks-pagination-problem-{width}.png'
                        if path.exists():
                            raise RuntimeError('Evidence file already exists')
                        page.screenshot(path=str(path), full_page=True)
                    page.locator('a[href="/discussions/102"]').click()
                    page.wait_for_url('**/discussions/102')
                    log('discussion-open', width=width)
                    backlink = page.locator('[data-catalog-backlinks] a[href="/published-problems/OP-1"]')
                    page.get_by_role('button', name='查看更多关联').click()
                    backlink.wait_for(state='visible')
                    if evidence:
                        path = Path(evidence) / f'catalog-backlinks-pagination-discussion-{width}.png'
                        if path.exists():
                            raise RuntimeError('Evidence file already exists')
                        page.screenshot(path=str(path), full_page=True)
                    endpoint = lambda url: urlsplit(url).path == '/api/v1/discussions/102/published-problems'
                    page.route(endpoint, lambda route: route.fulfill(status=503, body='unavailable'))
                    page.evaluate("window.dispatchEvent(new Event('focus'))")
                    backlink.wait_for(state='hidden')
                    page.get_by_text('关联问题暂不可用，请切回页面或刷新后重试。').wait_for(state='visible')
                    page.unroute(endpoint)
                    page.evaluate("window.dispatchEvent(new Event('focus'))")
                    page.get_by_role('button', name='查看更多关联').click()
                    backlink.wait_for(state='visible')
                    backlink.click()
                    page.wait_for_url('**/published-problems/OP-1')
                    assert not errors
                    results.append({'width': width, 'own_link_created': True, 'discussion_opened': True, 'backlink_opened': True,
                                    'no_horizontal_overflow': True, 'page_errors': errors})
                    log('width-done', width=width)
                finally:
                    context.close()
        finally:
            browser.close()
            log('browser-closed')
    log('driver-stopped')
    print(json.dumps(results, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1])
