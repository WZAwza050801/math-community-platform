"""Browser check against a synthetic loopback ASGI fixture; never use on real data."""
import json
from pathlib import Path
import sqlite3
import sys

from playwright.sync_api import sync_playwright


def main(base, database, screenshots):
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                                             headless=True)
        for width in (1100, 390):
            with sqlite3.connect(database) as db:
                db.execute("UPDATE users SET roles='[\"archive_editor\"]' WHERE forum_user_id='reviewer'")
            context = browser.new_context(viewport={'width': width, 'height': 844})
            context.add_init_script("Object.defineProperty(document, 'hidden', {get: () => false})")
            context.add_cookies([{'name': 'session', 'value': 'reviewer-session', 'url': base}])
            page = context.new_page()
            page.goto(base + '/discussions/102?postNumber=3')
            page.locator('[data-discussion-guard]').wait_for()
            links = page.locator('[data-research-link]')
            assert links.count() > 0 and links.first.is_visible()
            assert any('p-private' in value for value in links.all_inner_texts())
            with sqlite3.connect(database) as db:
                db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
            page.evaluate("window.dispatchEvent(new Event('blur'))")
            assert all(not links.nth(i).is_visible() for i in range(links.count()))
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.get_by_text('讨论内容或权限已变化', exact=False).wait_for()
            assert all(not links.nth(i).is_visible() for i in range(links.count()))
            response = context.request.get(base + '/api/v1/discussions/102')
            assert response.status == 200 and response.json()['problemUids'] == []
            if screenshots:
                page.screenshot(path=str(Path(screenshots) / f'research-role-revoked-{width}.png'), full_page=True)
            results.append({'width': width, 'research_links_hidden_after_revocation': True,
                            'fresh_discussion_still_available': True})
            context.close()
        browser.close()
    print(json.dumps(results, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else '')
