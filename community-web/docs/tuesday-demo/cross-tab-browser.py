"""Observe candidate page after changing synthetic accounts in a second tab."""
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = os.environ['GUARDED_JOURNEY_BASE']
PASSWORD = os.environ['GUARDED_JOURNEY_PASSWORD']
UID = 'op-2026-001622'
TARGET = Path(os.environ['GUARDED_JOURNEY_TARGET'])
DELAY_TEST = os.environ.get('GUARD_DELAY_TEST') == '1'
EXTRA_PAGES = os.environ.get('GUARD_EXTRA_PAGES') == '1'
LIST_PAGES = os.environ.get('GUARD_LIST_PAGES') == '1'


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
            if DELAY_TEST:
                context.add_init_script("window.BroadcastChannel = undefined; Storage.prototype.setItem = function () { throw new Error('blocked'); }; window.setInterval = function () { return 0; };")
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            page = context.new_page()
            page.set_default_timeout(20000)
            login(page, 'journey-reviewer')
            assert page.goto(BASE + '/problems/' + UID).status == 200
            page.locator('.problem-header h1').wait_for(state='visible')
            title = page.locator('.problem-header h1').inner_text().strip()
            assert len(title) > 8
            extra_pages = {}
            extra_load_ms = {}
            list_pages = {}
            if LIST_PAGES:
                for label, path in [('problems', '/problems'), ('search', '/search?scope=problem&q=' + UID)]:
                    listing = context.new_page()
                    assert listing.goto(BASE + path).status == 200
                    candidate = listing.locator('main a[href*="/problems/"]').first
                    candidate.wait_for(state='visible')
                    list_pages[label] = (listing, candidate.get_attribute('href'))
            if EXTRA_PAGES:
                for label, path, marker in [('index', '/internal/problem-index?q=' + UID, UID),
                        ('editorial', '/internal/editorial/' + UID, UID),
                        ('cards', '/internal/cards?q=OP-2E69EFFEB0CE', 'OP-2E69EFFEB0CE'),
                        ('card', '/internal/cards/OP-2E69EFFEB0CE', 'OP-2E69EFFEB0CE')]:
                    extra = context.new_page()
                    started = time.perf_counter()
                    assert extra.goto(BASE + path).status == 200
                    if extra.locator('#research-recheck-status').count():
                        extra.locator('#research-recheck-status').wait_for(state='hidden')
                    extra_load_ms[label] = round((time.perf_counter() - started) * 1000, 1)
                    assert marker in extra.locator('main').inner_text()
                    extra_pages[label] = (extra, marker)
                extra_pages['editorial'][0].locator('#review-body').fill('合成未提交的审校意见')
            if DELAY_TEST:
                for name in ('arm-delay', 'delay-pending', 'delay-release'):
                    (TARGET / name).unlink(missing_ok=True)
                (TARGET / 'arm-delay').touch()
                page.evaluate("window.dispatchEvent(new Event('focus'))")
                deadline = time.monotonic() + 5
                while not (TARGET / 'delay-pending').exists() and time.monotonic() < deadline:
                    page.wait_for_timeout(50)
                assert (TARGET / 'delay-pending').exists()
            other = context.new_page()
            other.bring_to_front()
            other.goto(BASE + '/account')
            other.get_by_role('button', name='退出这一台设备').click()
            login(other, 'journey-member')
            direct = other.request.get(BASE + '/problems/' + UID)
            member_pages_unguarded = None
            if LIST_PAGES:
                member_pages = [other.request.get(BASE + path) for path in ('/problems', '/search?scope=problem&q=' + UID)]
                member_pages_unguarded = all(response.status == 200 and 'id="research-recheck-status"' not in response.text()
                                             for response in member_pages)
            if DELAY_TEST:
                (TARGET / 'delay-release').touch()
                other.wait_for_timeout(500)
            page.bring_to_front()
            page.wait_for_timeout(1000)
            extra_visibility = {label: marker in extra.locator('main').inner_text() for label, (extra, marker) in extra_pages.items()}
            list_visibility = {label: listing.locator('main a').evaluate_all(
                "(nodes, href) => nodes.some(n => n.getAttribute('href') === href && getComputedStyle(n).visibility !== 'hidden' && n.getClientRects().length > 0)", href)
                for label, (listing, href) in list_pages.items()}
            search_query_hidden = not list_pages['search'][0].locator('header .finder').is_visible() if LIST_PAGES else None
            visible = title in page.locator('body').inner_text()
            title_visible = page.locator('.problem-header h1').is_visible()
            guarding = page.locator('html').evaluate("node => node.classList.contains('research-rechecking')")
            status = page.locator('#research-recheck-status').inner_text() if page.locator('#research-recheck-status').count() else None
            other.bring_to_front()
            other.goto(BASE + '/account')
            other.get_by_role('button', name='退出这一台设备').click()
            login(other, 'journey-reviewer')
            page.bring_to_front()
            if DELAY_TEST:
                page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.locator('.problem-header h1').wait_for(state='visible')
            reviewer_restored = page.locator('.problem-header h1').inner_text().strip() == title
            draft_preserved = None
            other_reviewer_hidden = None
            if EXTRA_PAGES:
                extra_pages['editorial'][0].bring_to_front()
                extra_pages['editorial'][0].locator('#research-recheck-status').wait_for(state='hidden')
                draft_preserved = extra_pages['editorial'][0].locator('#review-body').input_value() == '合成未提交的审校意见'
                other.bring_to_front()
                other.goto(BASE + '/account')
                other.get_by_role('button', name='退出这一台设备').click()
                login(other, 'journey-reviewer2')
                extra_pages['editorial'][0].bring_to_front()
                extra_pages['editorial'][0].get_by_text('内容暂不可用，请核对账号权限后重试。', exact=True).wait_for()
                other_reviewer_hidden = not extra_pages['editorial'][0].locator('#review-body').is_visible()
                other.bring_to_front()
                other.goto(BASE + '/account')
                other.get_by_role('button', name='退出这一台设备').click()
                login(other, 'journey-reviewer')
                page.bring_to_front()
                page.locator('.problem-header h1').wait_for(state='visible')
            context.set_offline(True)
            page.evaluate("window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))")
            page.get_by_text('内容暂不可用，请核对账号权限后重试。', exact=True).wait_for()
            offline_hidden = not page.locator('.problem-header h1').is_visible()
            context.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.locator('.problem-header h1').wait_for(state='visible')
            other.bring_to_front()
            other.goto(BASE + '/account')
            other.get_by_role('button', name='退出这一台设备').click()
            login(other, 'journey-member')
            page.bring_to_front()
            reload = page.reload(wait_until='domcontentloaded')
            results.append({'width': width, 'member_direct_status': direct.status,
                            'old_title_visible_after_switch': visible, 'reload_status': reload.status,
                            'title_element_visible_after_switch': title_visible, 'guard_active': guarding,
                            'guard_status': status, 'reviewer_restored': reviewer_restored, 'offline_hidden': offline_hidden,
                            'extra_uid_visible_after_switch': extra_visibility, 'extra_initial_load_and_recheck_ms': extra_load_ms,
                            'list_candidate_visible_after_switch': list_visibility,
                            'member_pages_unguarded': member_pages_unguarded, 'search_query_hidden': search_query_hidden,
                            'draft_preserved': draft_preserved, 'other_reviewer_hidden': other_reviewer_hidden,
                            'old_title_visible_after_reload': title in page.locator('body').inner_text()})
            context.close()
        browser.close()
    print(json.dumps({'widths': results}, ensure_ascii=False))


if __name__ == '__main__':
    main()
