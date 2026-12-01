"""Read a synthetic public catalog through an isolated browser and server."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main(base, upstream_port):
    out = []
    evidence = os.environ.get('PUBLIC_CATALOG_EVIDENCE')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN', ignore_https_errors=True)
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            context.add_cookies([{'name': 'session', 'value': 'member-session', 'url': base}])
            assert context.request.get(f'https://127.0.0.1:{upstream_port}/__test/reset').status == 204
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + '/published-problems')
            page.get_by_role('heading', name='已批准问题').wait_for()
            page.get_by_label('数学方向').select_option('geometry')
            page.locator('form[action="/published-problems"] button').click()
            page.wait_for_url('**/published-problems?*domain=geometry*')
            page.get_by_role('link', name='公开合成题').click()
            page.get_by_role('heading', name='公开合成题').wait_for()
            page.locator('.problem-section .katex').first.wait_for()
            page.get_by_text('查看原始陈述').click()
            page.locator('.katex').first.wait_for()
            assert 'PRIVATE-EXTRA-MARKER' not in page.locator('main').inner_text()
            assert page.locator('a[href^="javascript:"]').count() == 0
            dimensions = page.evaluate('({view: document.documentElement.clientWidth, page: document.documentElement.scrollWidth})')
            assert dimensions['page'] <= dimensions['view']
            if evidence:
                target = Path(evidence) / f'public-catalog-tls-{width}.png'
                if target.exists():
                    raise RuntimeError('Evidence file already exists')
                page.screenshot(path=str(target), full_page=True)
            assert context.request.get(f'https://127.0.0.1:{upstream_port}/__test/change').status == 204
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_text('已发布内容已变化或暂不可用，请刷新后重试。', exact=True).wait_for(timeout=5000)
            assert not page.get_by_role('heading', name='公开合成题').is_visible()
            assert context.request.get(f'https://127.0.0.1:{upstream_port}/__test/reset').status == 204
            page.reload()
            page.get_by_role('heading', name='公开合成题').wait_for()
            assert context.request.get(f'https://127.0.0.1:{upstream_port}/__test/withdraw').status == 204
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_text('已发布内容已变化或暂不可用，请刷新后重试。', exact=True).wait_for()
            assert not page.get_by_role('heading', name='公开合成题').is_visible()
            assert context.request.get(f'https://127.0.0.1:{upstream_port}/__test/reset').status == 204
            page.goto(base + '/published-problems')
            page.get_by_role('link', name='公开合成题').wait_for()
            assert context.request.get(f'https://127.0.0.1:{upstream_port}/__test/withdraw').status == 204
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_text('已发布内容已变化或暂不可用，请刷新后重试。', exact=True).wait_for()
            assert not page.get_by_role('link', name='公开合成题').is_visible()
            assert not errors
            out.append({'width': width, 'public_detail_visible': True, 'formula_rendered': True,
                        'no_horizontal_overflow': True, 'page_errors': errors})
            context.close()
        browser.close()
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
