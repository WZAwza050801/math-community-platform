"""Walk both private-demo paths on the live isolated v6 demo in one session.

Path 1 研究与审校 (reviewer): find -> verify -> version-bound review -> discuss -> approve -> back.
Path 2 社区使用与治理 (reader + staff): follow/bookmark -> quote reply -> pending -> approve -> notify -> jump.

Uses only the live demo's synthetic accounts and clearly marked synthetic content.
Media/emoji/attachment mixing is intentionally excluded (editor is paused by the user).
"""
import json
import os
from pathlib import Path
import re
import secrets
from urllib.parse import quote, urlsplit

from playwright.sync_api import sync_playwright

BASE = 'https://127.0.0.5:18969'
DEMO = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v6'
PASSWORD = json.loads((DEMO / 'local-credentials.json').read_text(encoding='utf8'))['password']
UID = 'op-2026-001622'
PID = 'OP-000001'
OUT = Path(__file__).resolve().parent


def login(page, role):
    page.goto(BASE + '/login')
    page.locator('input[name=email]').fill(f'demo-{role}@example.invalid')
    page.locator('input[name=password]').fill(PASSWORD)
    page.get_by_role('button', name='登录', exact=True).click()
    page.wait_for_url(BASE + '/account')


def submit_post(page, button, path, posts):
    """Pointer activation; fall back to Enter only when no POST was issued."""
    before = posts.count(path)
    try:
        with page.expect_response(lambda r: r.request.method == 'POST'
                                  and urlsplit(r.url).path == path, timeout=5000) as captured:
            button.click()
        return captured.value.status, 'pointer'
    except Exception as exc:
        if posts.count(path) != before:
            raise RuntimeError('A POST was sent without a confirmed response; refusing to repeat') from exc
        with page.expect_response(lambda r: r.request.method == 'POST'
                                  and urlsplit(r.url).path == path, timeout=10000) as captured:
            button.focus()
            button.press('Enter')
        return captured.value.status, 'keyboard fallback'


def shot(page, name):
    path = OUT / name
    if path.exists():
        raise RuntimeError('Evidence file already exists: ' + name)
    page.screenshot(path=str(path), full_page=True)


def main():
    result = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                                     headless=True)
        for width in (1100, 390):
            contexts, pages, errors, dialogs, posts = {}, {}, [], [], []
            for role in ('reviewer', 'reader', 'staff'):
                ctx = browser.new_context(ignore_https_errors=True, viewport={'width': width, 'height': 844}, locale='zh-CN')
                ctx.route('**/*', lambda route: route.continue_()
                          if urlsplit(route.request.url).hostname == '127.0.0.5' else route.abort())
                page = ctx.new_page()
                page.set_default_timeout(30000)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda req: posts.append(urlsplit(req.url).path) if req.method == 'POST' else None)
                page.on('dialog', lambda d: (dialogs.append(d.message), d.accept()))
                login(page, role)
                contexts[role], pages[role] = ctx, page
            reviewer, reader, staff = (pages[k] for k in ('reviewer', 'reader', 'staff'))

            # --- path 1: research / review ---
            assert reader.request.get(BASE + '/api/v1/problems/' + UID).status == 404
            assert reader.request.get(BASE + '/internal/editorial/' + UID).status == 404

            reviewer.bring_to_front()
            reviewer.goto(BASE + '/internal/problem-index')
            form = reviewer.locator('form.research-filters')
            result_href = f'a[href="/problems/{UID}"]'
            uid_query = re.compile(r'[?&]q=' + re.escape(UID))
            keyword_query = re.compile(r'[?&]q=' + re.escape(quote('几何')))
            form.locator('input[name=q]').fill(UID)
            reviewer.get_by_role('button', name='查找问题').click()
            reviewer.wait_for_url(uid_query, wait_until='load')
            reviewer.locator(result_href).first.wait_for()
            uid_hits = reviewer.locator('a[href^="/problems/"]').count()
            assert uid_hits == 1, uid_hits
            form.locator('input[name=q]').fill('几何')
            reviewer.get_by_role('button', name='查找问题').click()
            reviewer.wait_for_url(keyword_query, wait_until='load')
            keyword_hits = reviewer.locator('a[href^="/problems/"]').count()
            assert keyword_hits > 0, keyword_hits
            form.locator('input[name=q]').fill(UID)
            reviewer.get_by_role('button', name='查找问题').click()
            reviewer.wait_for_url(uid_query, wait_until='load')
            reviewer.locator(result_href).first.click()
            reviewer.wait_for_url(BASE + f'/problems/{UID}', wait_until='load')
            reviewer.locator('#problem-sources').wait_for()
            problem_text = reviewer.locator('main').inner_text()
            assert '来源' in problem_text or '论文' in problem_text
            shot(reviewer, f'demo-two-path-{width}-problem.png')

            reviewer.goto(BASE + f'/internal/editorial/{UID}')
            source_hash = reviewer.locator('input[name=source_hash]').input_value()
            revision = int(reviewer.locator('input[name=revision]').input_value())
            marker = f'私有演示两路径 {width} {secrets.token_hex(4)}：仅验证版本绑定，不代表数学审校。'
            reviewer.locator('#review-body').fill(marker)
            reviewer.locator('form[data-review-draft] button[type=submit]').click()
            reviewer.get_by_text(marker, exact=True).wait_for()

            reviewer.goto(BASE + '/problems/' + UID)
            reviewer.locator(f'a[href="/internal/problems/{UID}/discuss"]').first.click()
            reviewer.locator('input[name=problemUid]').wait_for()
            assert reviewer.locator('input[name=problemUid]').input_value() == UID
            title = f'【演示·两路径】子问题 {width} {secrets.token_hex(4)}'
            reviewer.locator('input[name=title]').fill(title)
            kind = reviewer.locator('select[name=topicKind]')
            if kind.count():
                kind.select_option('new_question')
            reviewer.locator('textarea[name=sourceMarkdown]').fill('仅供私有演示的合成子问题，不代表数学结论。')
            status, topic_method = submit_post(reviewer, reviewer.get_by_role('button', name='提交主题'),
                                               '/communities/research-problems/compose', posts)
            assert status in (200, 303), status
            reviewer.wait_for_url('**/account/posts**')
            mine = reviewer.request.get(BASE + '/api/v1/me/posts').json()['topics']
            matching = [x for x in mine if x['title'] == title]
            assert len(matching) == 1 and matching[0]['state'] == 'pending'
            topic = matching[0]['topicId']
            assert reader.request.get(f'{BASE}/api/v1/discussions/{topic}').status == 404

            staff.bring_to_front()
            staff.goto(BASE + '/staff/topics')
            section = staff.locator('section').filter(has_text=title)
            section.locator('textarea[name=reason]').fill('两路径演示：通过合成主题')
            section.get_by_role('button', name='通过', exact=True).click()
            section.wait_for(state='detached')
            reviewer.bring_to_front()
            reviewer.goto(BASE + '/problems/' + UID)
            reviewer.locator(f'a[href^="/discussions/{topic}"]').first.wait_for()

            # --- path 2: community / governance ---
            reader.bring_to_front()
            reader.goto(BASE + '/communities/research-problems')
            follow = reader.get_by_role('button', name='关注专题', exact=True)
            follow_added = bool(follow.count())
            if follow_added:
                follow.click()
            reader.get_by_role('button', name='取消关注专题', exact=True).wait_for()
            reader.goto(f'{BASE}/discussions/{topic}')
            reader.get_by_role('button', name='收藏讨论', exact=True).click()
            reader.get_by_role('button', name='取消收藏', exact=True).wait_for()
            existing = {n['id'] for n in reader.request.get(BASE + '/api/v1/me/notifications').json()['items']}
            reader.locator('#post-1').get_by_role('link', name='引用此楼').click()
            reader.get_by_role('heading', name='引用第 1 楼').wait_for()
            reply = f'【演示·两路径】引用回复 {width} {secrets.token_hex(4)}'
            reader.locator('textarea[name=sourceMarkdown]').fill(reply)
            status, reply_method = submit_post(reader, reader.get_by_role('button', name='发表引用'),
                                               f'/discussions/{topic}/reply', posts)
            assert status in (200, 303), status
            reader.wait_for_url('**/account/posts**')
            assert reply not in staff.request.get(f'{BASE}/api/v1/discussions/{topic}').text()
            staff.bring_to_front()
            staff.goto(BASE + '/staff/replies')
            pending = staff.locator('section').filter(has_text=reply)
            action = pending.locator('form').first.get_attribute('action')
            match = re.search(r'/staff/replies/(\d+)/(\d+)/approve', action)
            assert match and int(match.group(1)) == topic
            floor = int(match.group(2))
            pending.locator('textarea[name=reason]').fill('两路径演示：通过合成引用回复')
            pending.get_by_role('button', name='通过并公开').click()
            pending.wait_for(state='detached')
            reader.bring_to_front()
            reader.goto(f'{BASE}/discussions/{topic}?postNumber={floor}#post-{floor}')
            post = reader.locator(f'#post-{floor}')
            post.get_by_text(reply, exact=True).wait_for()
            post.locator(f'a[href="/discussions/{topic}?postNumber=1#post-1"]').wait_for()
            overflow = reader.evaluate('({w: document.documentElement.clientWidth, s: document.documentElement.scrollWidth})')
            assert overflow['s'] <= overflow['w'], overflow
            shot(reader, f'demo-two-path-{width}-discussion.png')
            added = [n for n in reader.request.get(BASE + '/api/v1/me/notifications').json()['items']
                     if n['id'] not in existing and n['body'] == '你的回复已通过审核。']
            assert len(added) == 1
            reader.goto(BASE + '/account/notifications')
            reader.locator(f'form[action="/account/notifications/{added[0]["id"]}/read"] button').click()
            reader.wait_for_url('**/account/posts#my-replies')
            own = reader.locator('section').filter(has_text=reply)
            own.get_by_role('link', name='查看楼层').click()
            reader.locator(f'#post-{floor}').get_by_text(reply, exact=True).wait_for()
            reader.goto(BASE + '/account/bookmarks')
            reader.get_by_role('link', name=title).first.wait_for()
            reader.goto(BASE + '/account/following')
            reader.get_by_role('link', name=title).first.wait_for()
            notices = reviewer.request.get(BASE + '/api/v1/me/notifications').json()['items']
            author_notified = any(n.get('topicId') == topic and n.get('postNumber') == floor for n in notices)

            assert not errors, errors
            result.append({
                'width': width, 'topic_id': topic, 'reply_floor': floor,
                'keyword_hits_geometry': keyword_hits, 'source_hash': source_hash, 'revision': revision,
                'review_submitted': True, 'topic_submission': topic_method, 'reply_submission': reply_method,
                'reader_blocked_candidate': True, 'problem_shows_discussion': True,
                'pending_hidden': True, 'quote_to_original': True, 'notification_jump': True,
                'bookmark': True, 'follow': True, 'follow_added': follow_added,
                'author_reply_notified': author_notified, 'no_horizontal_overflow': True, 'dialogs': dialogs,
            })
            for ctx in contexts.values():
                ctx.request.post(BASE + '/api/v1/auth/logout')
                ctx.close()
        browser.close()
    out = OUT / 'demo-two-path-result.json'
    if out.exists():
        raise RuntimeError('Evidence result already exists')
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
