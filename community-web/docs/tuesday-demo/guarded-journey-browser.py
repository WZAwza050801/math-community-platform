"""Exercise an isolated local demo with synthetic logins in real Chrome."""
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

BASE = os.environ['GUARDED_JOURNEY_BASE']
PASSWORD = os.environ['GUARDED_JOURNEY_PASSWORD']
OUT = Path(os.environ['GUARDED_JOURNEY_EVIDENCE'])
RUN = os.environ['GUARDED_JOURNEY_RUN']
UID = 'op-2026-001622'


def login(page, handle):
    page.goto(BASE + '/login')
    page.locator('input[name=email]').fill(handle + '@example.invalid')
    page.locator('input[name=password]').fill(PASSWORD)
    page.get_by_role('button', name='登录', exact=True).click()
    page.wait_for_url(BASE + '/account')


def screenshot(page, name):
    path = OUT / name
    if path.exists():
        raise RuntimeError('Evidence file already exists: ' + name)
    page.screenshot(path=str(path), full_page=False)


def submit_button(page, button, url_path, posts, probe_name):
    """Try a pointer activation; retry with Enter only if no POST was issued."""
    before = posts.count(url_path)
    try:
        with page.expect_response(lambda response: response.request.method == 'POST'
                                  and urlsplit(response.url).path == url_path, timeout=5000) as result:
            button.click()
        return result.value, {'method': 'pointer'}
    except Exception as exc:
        if posts.count(url_path) != before:
            raise RuntimeError('A POST was sent without a confirmed response; refusing to repeat') from exc
        diagnostics = page.evaluate(f'({{event: window.{probe_name}, pointer: window.__journeyPointer || []}})')
        with page.expect_response(lambda response: response.request.method == 'POST'
                                  and urlsplit(response.url).path == url_path, timeout=7000) as result:
            button.focus()
            button.press('Enter')
        return result.value, {'method': 'keyboard fallback after no POST', 'pointer_probe': diagnostics}


def run():
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                                             headless=True)
        for width in (1100, 390):
            contexts, pages, errors, dialogs, posts = {}, {}, [], [], []
            for role in ('reviewer', 'member', 'staff'):
                context = browser.new_context(ignore_https_errors=True, viewport={'width': width, 'height': 844},
                                              locale='zh-CN')
                context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1'
                              else route.abort())
                page = context.new_page()
                page.set_default_timeout(30000)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda request: posts.append(urlsplit(request.url).path) if request.method == 'POST' else None)
                def handle_dialog(dialog):
                    dialogs.append(dialog.message)
                    dialog.accept()
                page.on('dialog', handle_dialog)
                login(page, 'journey-' + role)
                contexts[role], pages[role] = context, page
            reviewer, member, staff = pages['reviewer'], pages['member'], pages['staff']
            assert member.request.get(BASE + '/api/v1/problems/' + UID).status == 404
            assert member.request.get(BASE + '/internal/editorial/' + UID).status == 404

            reviewer.bring_to_front()
            reviewer.goto(BASE + '/internal/problem-index')
            reviewer.locator('form.research-filters input[name=q]').fill(UID)
            reviewer.get_by_role('button', name='查找问题').click()
            reviewer.locator(f'a[href="/problems/{UID}"]').first.click()
            problem_text = reviewer.locator('main').inner_text()
            assert '来源' in problem_text or '论文' in problem_text
            reviewer.locator(f'a[href="/internal/editorial/{UID}"]').first.click()
            source_hash = reviewer.locator('input[name=source_hash]').input_value()
            revision = int(reviewer.locator('input[name=revision]').input_value())
            review_marker = f'隔离流程演示 {width}：只验证版本绑定，不代表数学审核。'
            reviewer.locator('#review-body').fill(review_marker)
            reviewer.locator('form[data-review-draft] button[type=submit]').click()
            reviewer.get_by_text(review_marker, exact=True).wait_for()

            reviewer.goto(BASE + '/problems/' + UID)
            reviewer.locator(f'a[href="/internal/problems/{UID}/discuss"]').click()
            assert reviewer.locator('input[name=problemUid]').input_value() == UID
            title = f'隔离流程演示 {width} 的子问题'
            body = f'隔离流程演示 {width}：请核对问题中的条件。'
            reviewer.locator('input[name=title]').fill(title)
            reviewer.locator('select[name=topicKind]').select_option('new_question')
            reviewer.locator('textarea[name=sourceMarkdown]').fill(body)
            reviewer.locator('form[data-editor-draft]').evaluate('''form => {
              window.__journeySubmit = 'not-fired';
              window.__journeyInvalid = [];
              form.addEventListener('invalid', event => window.__journeyInvalid.push(event.target.name), true);
              form.addEventListener('submit', event => queueMicrotask(() => {
                window.__journeySubmit = event.defaultPrevented ? 'prevented' : 'allowed';
              }));
            }''')
            reviewer.get_by_role('button', name='提交主题').evaluate('''button => {
              window.__journeyClick = 'not-fired';
              window.__journeyPointer = [];
              for (const type of ['pointerdown', 'pointerup']) document.addEventListener(type, event => {
                const target = event.target;
                window.__journeyPointer.push({type, tag: target.tagName, id: target.id,
                  className: typeof target.className === 'string' ? target.className : '',
                  submit: target === button, x: Math.round(event.clientX), y: Math.round(event.clientY)});
              }, true);
              button.addEventListener('click', event => queueMicrotask(() => {
                window.__journeyClick = event.defaultPrevented ? 'prevented' : 'allowed';
              }));
            }''')
            try:
                submission, topic_activation = submit_button(reviewer, reviewer.get_by_role('button', name='提交主题'),
                    '/communities/research-problems/compose', posts, '__journeyClick')
            except Exception as exc:
                form = reviewer.locator('form[data-editor-draft]')
                invalid = form.locator(':invalid').evaluate_all('(els) => els.map(el => el.name || el.tagName)')
                draft_status = form.locator('[data-draft-status]').inner_text()
                file_status = form.locator('[data-file-status]').inner_text()
                file_ids = form.locator('[data-file-ids]').input_value()
                pending = form.locator('[data-file-pending]').input_value()
                button = reviewer.get_by_role('button', name='提交主题').evaluate(
                    "el => ({type: el.type, form: el.form?.getAttribute('action'), disabled: el.disabled})")
                raise RuntimeError(f'No compose response; invalid={invalid}, draft={draft_status}, '
                                   f'file_status={file_status}, files={file_ids}, pending={pending}, dialogs={dialogs}, '
                                   f'action={form.get_attribute("action")}, button={button}, '
                                   f'click={reviewer.evaluate("window.__journeyClick")}, '
                                   f'invalid_events={reviewer.evaluate("window.__journeyInvalid")}, '
                                   f'submit={reviewer.evaluate("window.__journeySubmit")}, posts={posts}') from exc
            if submission.status >= 400:
                message = reviewer.locator('.state.error').first
                raise RuntimeError(f'Compose failed ({submission.status}): '
                                   + (message.inner_text() if message.count() else 'no visible error'))
            reviewer.wait_for_url('**/account/posts**')
            reviewer.locator('li').filter(has_text=title).get_by_text('待审', exact=False).wait_for()

            staff.bring_to_front()
            staff.goto(BASE + '/staff/topics')
            pending = staff.locator('section').filter(has_text=title)
            action = pending.locator('form').first.get_attribute('action')
            topic = int(re.search(r'/staff/topics/(\d+)/decision', action).group(1))
            pending.locator('textarea[name=reason]').fill('隔离演示：审核测试主题')
            pending.get_by_role('button', name='通过', exact=True).click()
            staff.locator('section').filter(has_text=title).wait_for(state='detached')
            reviewer.bring_to_front()
            reviewer.goto(BASE + '/problems/' + UID)
            reviewer.locator(f'a[href^="/discussions/{topic}"]').first.wait_for()

            member.bring_to_front()
            member.goto(BASE + '/communities/research-problems')
            follow = member.get_by_role('button', name='关注专题', exact=True)
            if follow.count():
                follow.click()
            member.get_by_role('button', name='取消关注专题', exact=True).wait_for()
            member.goto(f'{BASE}/discussions/{topic}')
            assert UID not in member.content()
            member.get_by_role('button', name='收藏讨论', exact=True).click()
            member.get_by_role('button', name='取消收藏', exact=True).wait_for()
            member.locator('#post-1').get_by_role('link', name='引用此楼').click()
            member.get_by_role('heading', name='引用第 1 楼').wait_for()
            reply_marker = f'隔离流程引用 {width}：进一步核对条件。'
            member.locator('textarea[name=sourceMarkdown]').fill(reply_marker)
            member.locator('form[data-editor-draft]').evaluate('''form => {
              window.__journeyReply = {submit: 'not-fired', invalid: []};
              form.addEventListener('invalid', event => window.__journeyReply.invalid.push(event.target.name), true);
              form.addEventListener('submit', event => queueMicrotask(() => {
                window.__journeyReply.submit = event.defaultPrevented ? 'prevented' : 'allowed';
              }));
            }''')
            member.get_by_role('button', name='发表引用').evaluate('''button => {
              window.__journeyReply.click = 'not-fired';
              button.addEventListener('click', event => queueMicrotask(() => {
                window.__journeyReply.click = event.defaultPrevented ? 'prevented' : 'allowed';
              }));
            }''')
            try:
                posted, reply_activation = submit_button(member, member.get_by_role('button', name='发表引用'),
                    f'/discussions/{topic}/reply', posts, '__journeyReply')
            except Exception as exc:
                form = member.locator('form[data-editor-draft]')
                raise RuntimeError(f'No reply response: state={member.evaluate("window.__journeyReply")}, '
                    f'draft={form.locator("[data-draft-status]").inner_text()}, '
                    f'file={form.locator("[data-file-status]").inner_text()}, dialogs={dialogs}, posts={posts}') from exc
            if posted.status >= 400:
                raise RuntimeError(f'Reply returned {posted.status}')
            member.wait_for_url('**/account/posts**')
            member.locator('section').filter(has_text=reply_marker).get_by_text('待审', exact=False).wait_for()
            assert reply_marker not in reviewer.request.get(f'{BASE}/api/v1/discussions/{topic}').text()

            staff.bring_to_front()
            staff.goto(BASE + '/staff/replies')
            pending_reply = staff.locator('section').filter(has_text=reply_marker)
            action = pending_reply.locator('form').first.get_attribute('action')
            match = re.search(r'/staff/replies/(\d+)/(\d+)/approve', action)
            assert int(match.group(1)) == topic
            floor = int(match.group(2))
            pending_reply.locator('textarea[name=reason]').fill('隔离演示：审核测试回复')
            pending_reply.get_by_role('button', name='通过并公开').click()
            staff.locator('section').filter(has_text=reply_marker).wait_for(state='detached')
            member.bring_to_front()
            member.goto(f'{BASE}/discussions/{topic}?postNumber={floor}#post-{floor}')
            post = member.locator(f'#post-{floor}')
            post.get_by_text(reply_marker, exact=False).wait_for()
            original = post.locator(f'a[href="/discussions/{topic}?postNumber=1#post-1"]')
            original.wait_for()
            dimensions = member.evaluate('({width: document.documentElement.clientWidth, scroll: document.documentElement.scrollWidth})')
            assert dimensions['scroll'] <= dimensions['width']
            screenshot(member, f'guarded-journey-{RUN}-discussion-{width}.png')
            original.click()
            member.locator('#post-1').wait_for()
            member.goto(BASE + '/account/notifications')
            notice = member.locator('section').filter(has_text='你的回复已通过审核。').filter(
                has=member.locator('form[data-notification-read]')).first
            notice.get_by_role('button', name='标为已读并打开').click()
            member.wait_for_url('**/account/posts#my-replies')
            own_reply = member.locator('section').filter(has_text=reply_marker)
            own_reply.get_by_text('已公开', exact=False).wait_for()
            own_reply.get_by_role('link', name='查看楼层').click()
            member.locator(f'#post-{floor}').get_by_text(reply_marker, exact=False).wait_for()
            member.goto(BASE + '/account/bookmarks')
            member.get_by_role('link', name=title).first.wait_for()
            member.goto(BASE + '/account/following')
            member.get_by_role('link', name=title).first.wait_for()
            notices = reviewer.request.get(BASE + '/api/v1/me/notifications').json()['items']
            assert any(item.get('topicId') == topic and item.get('postNumber') == floor for item in notices)
            assert not errors, errors
            results.append({'viewport': width, 'topic': topic, 'reply_floor': floor, 'pending_hidden': True,
                            'reviewer_source_link': True, 'member_candidate_blocked': True,
                            'quote_and_original': True, 'review_notification_to_floor': True, 'bookmark_and_follow': True,
                            'topic_activation': topic_activation, 'reply_activation': reply_activation, 'dialogs': dialogs,
                            'source_hash': source_hash, 'revision': revision, 'review_marker': review_marker})
            for context in contexts.values():
                context.close()
        browser.close()
    print(json.dumps({'widths': results}, ensure_ascii=False))


if __name__ == '__main__':
    run()
