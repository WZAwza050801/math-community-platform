"""Check the separate live v6 using only explicitly labelled synthetic contributions."""
import json
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit

import httpx
from playwright.sync_api import sync_playwright

BASE = 'https://127.0.0.5:18969'
DEMO = Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
PASSWORD = json.loads((DEMO/'local-credentials.json').read_text(encoding='utf8'))['password']
UID = 'op-2026-001622'
PID = 'OP-000001'


def main():
    results = {'roles':{},'browser':[],'synthetic_writes':True}
    with httpx.Client(base_url=BASE,verify=str(DEMO/'localhost-cert.pem'),trust_env=False,timeout=30) as client:
        assert client.get('/health/live').status_code == 200
        assert client.get('/api/v1/problems/'+UID).status_code == 401
        for role in ('reviewer','reader','staff'):
            login = client.post('/api/v1/auth/login',json={'email':f'demo-{role}@example.invalid','password':PASSWORD})
            assert login.status_code == 200
            candidate = client.get('/api/v1/problems/'+UID)
            assert candidate.status_code == (200 if role=='reviewer' else 404)
            published = client.get('/api/v1/published-problems/'+PID)
            assert published.status_code == 200 and published.json()['identity']['title']=='演示题：加法结合律'
            assert 'no-store' in published.headers.get('cache-control','')
            assert client.post('/api/v1/auth/logout').status_code == 200
            results['roles'][role] = 'passed'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True)
        for width in (1100,390):
            context = browser.new_context(ignore_https_errors=True,viewport={'width':width,'height':844},locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.5' else route.abort())
            page = context.new_page()
            page.set_default_timeout(20000)
            errors=[]
            page.on('pageerror',lambda error: errors.append(str(error)))
            page.goto(BASE+'/login')
            page.locator('[name=email]').fill('demo-reader@example.invalid')
            page.locator('[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='登录',exact=True).click()
            page.wait_for_url(BASE+'/account')
            page.goto(BASE+'/published-problems/'+PID)
            page.get_by_role('heading',name='演示题：加法结合律').wait_for()
            page.get_by_text('发起讨论',exact=True).click()
            page.get_by_role('link',name='问题讨论',exact=True).click()
            page.get_by_role('link',name='子问题',exact=True).click()
            assert page.locator('[name=publishedProblem]').input_value()==PID
            title=f'【合成联验】子问题 {width} {secrets.token_hex(4)}'
            page.locator('[name=title]').fill(title)
            page.locator('[name=sourceMarkdown]').fill('仅供私有演示的合成投稿，不代表数学结论。')
            submit=page.get_by_role('button',name='提交主题')
            submit.click()
            fallback=False
            try:
                page.wait_for_url(lambda url:urlsplit(url).path=='/account/posts',timeout=3000)
            except Exception:
                mine=context.request.get(BASE+'/api/v1/me/posts').json()['topics']
                if any(item.get('title')==title for item in mine): raise AssertionError('Submission stored but navigation unconfirmed')
                fallback=True
                submit.focus();submit.press('Enter')
                page.wait_for_url(lambda url:urlsplit(url).path=='/account/posts',timeout=10000)
            mine=context.request.get(BASE+'/api/v1/me/posts').json()['topics']
            matches=[item for item in mine if item.get('title')==title]
            assert len(matches)==1 and matches[0]['state']=='pending'
            topic=matches[0]['topicId']
            assert all(item['topicId']!=topic for item in context.request.get(BASE+'/api/v1/published-problems/'+PID).json()['discussions'])
            member=next(cookie['value'] for cookie in context.cookies() if cookie['name']=='session')
            staff=context.request.post(BASE+'/api/v1/auth/login',data={'email':'demo-staff@example.invalid','password':PASSWORD})
            assert staff.status==200
            approved=context.request.post(BASE+f'/api/v1/staff/topics/{topic}/decision',headers={'X-CSRF-Token':staff.json()['csrf']},
                data={'action':'approve','reason':'合成联验','expectedVersion':1,'intentId':'v6-check-'+secrets.token_hex(8)})
            assert approved.status==200,approved.text()
            context.request.post(BASE+'/api/v1/auth/logout')
            context.add_cookies([{'name':'session','value':member,'url':BASE}])
            page.goto(BASE+'/published-problems/'+PID)
            page.locator(f'a[href="/discussions/{topic}"]').wait_for(state='visible')
            page.locator(f'a[href="/discussions/{topic}"]').click()
            page.locator(f'[data-catalog-backlinks] a[href="/published-problems/{PID}"]').wait_for(state='visible')
            page.locator(f'[data-catalog-backlinks] a[href="/published-problems/{PID}"]').click()
            page.get_by_role('heading',name='演示题：加法结合律').wait_for()
            assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
            image=Path(__file__).with_name(f'frozen-demo-v6-live-{width}.png')
            if image.exists(): raise RuntimeError('Evidence image already exists')
            page.screenshot(path=str(image),full_page=True)
            assert not errors
            results['browser'].append({'width':width,'topic_id':topic,'pending_review':True,'auto_link':True,
                                       'return_link':True,'keyboard_fallback':fallback})
            context.request.post(BASE+'/api/v1/auth/logout')
            context.close()
        browser.close()
    out=Path(__file__).with_name('frozen-demo-v6-live-result.json')
    if out.exists(): raise RuntimeError('Evidence result already exists')
    out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(results,ensure_ascii=False))

if __name__=='__main__': main()
