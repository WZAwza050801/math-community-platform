"""Browser-only governance journey against the runner's isolated HTTPS copy."""
import json
import os
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

BASE = os.environ['GOVERNANCE_BROWSER_BASE']
PASSWORD = os.environ['GOVERNANCE_BROWSER_PASSWORD']
TARGET = Path(os.environ['GOVERNANCE_BROWSER_TARGET']).resolve(strict=True)
OUT = Path(os.environ['GOVERNANCE_BROWSER_EVIDENCE'])
RUN = os.environ['GOVERNANCE_BROWSER_RUN']


def login(page, handle):
    page.goto(BASE + '/login')
    page.locator('input[name=email]').fill(handle + '@example.invalid')
    page.locator('input[name=password]').fill(PASSWORD)
    page.get_by_role('button', name='登录', exact=True).click()
    page.wait_for_url(BASE + '/account')


def screenshot(page, width, label):
    path = OUT / f'governance-browser-{RUN}-{width}-{label}.png'
    if path.exists():
        raise RuntimeError('Evidence already exists: ' + path.name)
    page.screenshot(path=str(path), full_page=False)


def run():
    records = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            contexts, pages, errors = [], {}, []
            for role, handle in [('reporter', 'gov-reporter'), ('subject', 'demo-reviewer'),
                                 ('first', 'gov-staff-one'), ('second', 'gov-staff-two')]:
                context = browser.new_context(ignore_https_errors=True, viewport={'width': width, 'height': 844}, locale='zh-CN')
                context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1'
                              else route.abort())
                page = context.new_page()
                page.set_default_timeout(20000)
                page.on('pageerror', lambda error: errors.append(str(error)))
                login(page, handle)
                contexts.append(context)
                pages[role] = page
            reporter, subject, first, second = (pages[name] for name in ('reporter', 'subject', 'first', 'second'))
            report_note = f'隔离浏览器举报 {width}'
            decision_reason = f'隔离浏览器处理 {width}'
            appeal_reason = f'隔离浏览器申诉 {width}'
            review_reason = f'隔离浏览器独立复核 {width}'
            reporter.goto(BASE + '/discussions/2')
            report = reporter.locator('#post-1 form[action="/discussions/2/report"]')
            report.locator('select[name=ruleCode]').select_option('abuse')
            report.locator('input[name=note]').fill(report_note)
            report.get_by_role('button', name='提交举报').click()
            reporter.get_by_role('heading', name='举报已受理').wait_for()
            receipt_url = reporter.url
            assert subject.goto(receipt_url).status == 404
            assert reporter.goto(BASE + '/staff/moderation').status == 403

            first.goto(BASE + '/staff/moderation')
            panel = first.locator('section.panel').filter(has_text=report_note)
            panel.locator('textarea[name=reason]').fill(decision_reason)
            panel.locator('input[name=restrictionKind]').check()
            panel.get_by_role('button', name='确认成立并记录风评').click()
            assert first.locator('section.panel').filter(has_text=report_note).count() == 0

            subject.goto(BASE + '/account/reputation')
            entry = subject.locator('article.reading > section').filter(has_text=decision_reason)
            assert '发表限制生效中' in entry.inner_text()
            entry.locator('textarea[name=reason]').fill(appeal_reason)
            entry.get_by_role('button', name='提交申诉').click()
            entry = subject.locator('article.reading > section').filter(has_text=decision_reason)
            assert '待复核' in entry.inner_text()
            screenshot(subject, width, 'appeal')

            first.goto(BASE + '/staff/moderation')
            panel = first.locator('section.panel').filter(has_text=appeal_reason)
            assert '原处理人不能复核' in panel.inner_text()
            assert panel.get_by_role('button', name='撤销原决定').is_disabled()
            with sqlite3.connect(TARGET / 'site.sqlite') as db:
                assert db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='gov-staff-two'").rowcount == 1
            assert second.goto(BASE + '/staff/moderation').status == 403
            with sqlite3.connect(TARGET / 'site.sqlite') as db:
                assert db.execute("UPDATE users SET roles='[\"staff\"]' WHERE forum_user_id='gov-staff-two'").rowcount == 1
            second.goto(BASE + '/staff/moderation')
            panel = second.locator('section.panel').filter(has_text=appeal_reason)
            panel.locator('textarea[name=reason]').fill(review_reason)
            screenshot(second, width, 'review')
            panel.get_by_role('button', name='撤销原决定').click()
            assert second.locator('section.panel').filter(has_text=appeal_reason).count() == 0

            subject.goto(BASE + '/account/reputation')
            entry = subject.locator('article.reading > section').filter(has_text=decision_reason)
            assert '已撤销原决定' in entry.inner_text() and '本条发表限制已结束' in entry.inner_text()
            assert review_reason in entry.inner_text()
            reporter.goto(BASE + '/users/demo-reviewer')
            assert review_reason not in reporter.locator('main').inner_text()
            assert not errors, errors
            records.append({'width': width, 'receipt_other_user': 404, 'reporter_staff_page': 403,
                            'original_reviewer_disabled': True, 'revoked_staff_page': 403,
                            'independent_review': 'reversed', 'restriction_ended': True,
                            'private_reason_hidden_on_profile': True, 'page_errors': []})
            for context in contexts:
                context.close()
        browser.close()
    return {'browser': 'Chrome headless', 'widths': records, 'scope': 'isolated synthetic governance'}


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False))
