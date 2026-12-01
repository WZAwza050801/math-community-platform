"""Validate additive synthetic community flows against the isolated running v6 demo."""
import json
import os
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE='https://127.0.0.5:18969'
DEMO=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
PASSWORD=json.loads((DEMO/'local-credentials.json').read_text(encoding='utf8'))['password']
PID='OP-000001'


def login(page,role):
    page.goto(BASE+'/login')
    page.locator('[name=email]').fill(f'demo-{role}@example.invalid')
    page.locator('[name=password]').fill(PASSWORD)
    page.get_by_role('button',name='登录',exact=True).click()
    page.wait_for_url(BASE+'/account')


def submit(page,button,path,posts):
    before=posts.count(path)
    try:
        with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path==path,timeout=4000) as captured:
            button.click()
        return captured.value.status,'pointer'
    except Exception as exc:
        if posts.count(path)!=before: raise RuntimeError('POST sent without confirmed response; refusing repeat') from exc
        with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path==path,timeout=10000) as captured:
            button.focus();button.press('Enter')
        return captured.value.status,'keyboard fallback'


def main():
    result=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True)
        for width in (1100,390):
            contexts={};pages={};errors=[];posts=[]
            for role in ('author','reader','staff'):
                ctx=browser.new_context(ignore_https_errors=True,viewport={'width':width,'height':844},locale='zh-CN')
                ctx.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.5' else route.abort())
                page=ctx.new_page();page.set_default_timeout(25000)
                page.on('pageerror',lambda err:errors.append(str(err)))
                page.on('request',lambda req:posts.append(urlsplit(req.url).path) if req.method=='POST' else None)
                login(page,role);contexts[role]=ctx;pages[role]=page
            author,reader,staff=(pages[k] for k in ('author','reader','staff'))
            assert reader.request.get(BASE+'/api/v1/problems/op-2026-001622').status==404
            author.goto(BASE+'/published-problems/'+PID)
            author.get_by_text('发起讨论',exact=True).click()
            author.get_by_role('link',name='问题讨论',exact=True).click()
            author.get_by_role('link',name='尝试记录',exact=True).click()
            title=f'【合成联验】引用流程 {width} {secrets.token_hex(4)}'
            author.locator('[name=title]').fill(title)
            author.locator('[name=sourceMarkdown]').fill('仅供演示的合成尝试记录，不代表数学结论。')
            status,topic_method=submit(author,author.get_by_role('button',name='提交主题'),'/communities/research-problems/compose',posts)
            assert status in (200,303),status
            author.wait_for_url('**/account/posts**')
            mine=author.request.get(BASE+'/api/v1/me/posts').json()['topics']
            matching=[x for x in mine if x['title']==title]
            assert len(matching)==1 and matching[0]['state']=='pending'
            topic=matching[0]['topicId']
            assert reader.request.get(f'{BASE}/api/v1/discussions/{topic}').status==404
            staff.goto(BASE+'/staff/topics')
            section=staff.locator('section').filter(has_text=title)
            section.locator('textarea[name=reason]').fill('合成联验：通过主题')
            section.get_by_role('button',name='通过',exact=True).click()
            section.wait_for(state='detached')
            reader.goto(BASE+'/communities/research-problems')
            follow=reader.get_by_role('button',name='关注专题',exact=True)
            follow_changed=bool(follow.count())
            if follow_changed: follow.click()
            reader.get_by_role('button',name='取消关注专题',exact=True).wait_for()
            reader.goto(f'{BASE}/discussions/{topic}')
            reader.get_by_role('button',name='收藏讨论',exact=True).click()
            reader.get_by_role('button',name='取消收藏',exact=True).wait_for()
            existing={n['id'] for n in reader.request.get(BASE+'/api/v1/me/notifications').json()['items']}
            reader.locator('#post-1').get_by_role('link',name='引用此楼').click()
            reader.get_by_role('heading',name='引用第 1 楼').wait_for()
            reply=f'【合成联验】引用回复 {width} {secrets.token_hex(4)}'
            reader.locator('textarea[name=sourceMarkdown]').fill(reply)
            status,reply_method=submit(reader,reader.get_by_role('button',name='发表引用'),f'/discussions/{topic}/reply',posts)
            assert status in (200,303),status
            reader.wait_for_url('**/account/posts**')
            assert reply not in author.request.get(f'{BASE}/api/v1/discussions/{topic}').text()
            staff.goto(BASE+'/staff/replies')
            pending=staff.locator('section').filter(has_text=reply)
            action=pending.locator('form').first.get_attribute('action')
            match=re.search(r'/staff/replies/(\d+)/(\d+)/approve',action)
            assert match and int(match.group(1))==topic
            floor=int(match.group(2))
            pending.locator('textarea[name=reason]').fill('合成联验：通过引用回复')
            pending.get_by_role('button',name='通过并公开').click()
            pending.wait_for(state='detached')
            reader.goto(f'{BASE}/discussions/{topic}?postNumber={floor}#post-{floor}')
            reader.locator(f'#post-{floor}').get_by_text(reply,exact=True).wait_for()
            reader.locator(f'#post-{floor}').get_by_role('link',name=f'引用讨论 {topic} 第 1 楼',exact=True).click()
            reader.locator('#post-1').get_by_text('仅供演示的合成尝试记录，不代表数学结论。',exact=True).wait_for()
            reader.locator(f'[data-catalog-backlinks] a[href="/published-problems/{PID}"]').click()
            reader.get_by_role('heading',name='演示题：加法结合律').wait_for()
            notes=reader.request.get(BASE+'/api/v1/me/notifications').json()['items']
            added=[n for n in notes if n['id'] not in existing and n['body']=='你的回复已通过审核。']
            assert len(added)==1
            reader.goto(BASE+'/account/notifications')
            reader.locator(f'form[action="/account/notifications/{added[0]["id"]}/read"] button').click()
            reader.wait_for_url('**/account/posts#my-replies')
            own=reader.locator('section').filter(has_text=reply)
            own.get_by_role('link',name='查看楼层').click()
            reader.locator(f'#post-{floor}').get_by_text(reply,exact=True).wait_for()
            reader.goto(BASE+'/account/bookmarks')
            reader.get_by_role('link',name=title).first.wait_for()
            reader.goto(BASE+'/account/following')
            reader.get_by_role('link',name=title).first.wait_for()
            notifications=author.request.get(BASE+'/api/v1/me/notifications').json()['items']
            assert any(n.get('topicId')==topic and n.get('postNumber')==floor for n in notifications)
            reader.goto(f'{BASE}/discussions/{topic}?postNumber={floor}#post-{floor}')
            assert reader.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth')
            image=Path(__file__).with_name(f'frozen-demo-v6-community-{width}.png')
            if image.exists():raise RuntimeError('Evidence image already exists')
            reader.screenshot(path=str(image),full_page=True)
            assert not errors,errors
            result.append({'width':width,'topic_id':topic,'reply_floor':floor,'pending_hidden':True,'quote_origin':True,
                'problem_backlink':True,'notification_jump':True,'bookmark':True,'follow':True,'follow_added':follow_changed,
                'topic_submission':topic_method,'reply_submission':reply_method})
            for ctx in contexts.values():ctx.request.post(BASE+'/api/v1/auth/logout');ctx.close()
        browser.close()
    path=Path(__file__).with_name('frozen-demo-v6-community-result.json')
    if path.exists():raise RuntimeError('Evidence result already exists')
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
