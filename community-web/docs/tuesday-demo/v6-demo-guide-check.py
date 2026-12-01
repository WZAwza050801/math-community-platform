"""Read-only checks for the documented live v6 demonstration, no saved credentials."""
import json,os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
BASE='https://127.0.0.5:18969'
DEMO=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
PASSWORD=json.loads((DEMO/'local-credentials.json').read_text(encoding='utf8'))['password']
UID='op-2026-001622';PID='OP-000001'

def main():
    output=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True)
        try:
            for width in (1100,390):
                results={}; contexts=[]
                try:
                    for role in ('reviewer','reader','staff'):
                        context=browser.new_context(ignore_https_errors=True,viewport={'width':width,'height':844},locale='zh-CN')
                        contexts.append(context)
                        context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.5' else route.abort())
                        page=context.new_page();page.set_default_timeout(25000)
                        page.goto(BASE+'/login');page.locator('[name=email]').fill(f'demo-{role}@example.invalid');page.locator('[name=password]').fill(PASSWORD)
                        page.get_by_role('button',name='登录',exact=True).click();page.wait_for_url(BASE+'/account')
                        if role=='reviewer':
                            page.goto(BASE+'/internal/problem-index');page.locator('form.research-filters input[name=q]').fill(UID)
                            page.get_by_role('button',name='查找问题').click();page.locator(f'a[href="/problems/{UID}"]').first.click()
                            page.locator(f'a[href="/internal/editorial/{UID}"]').first.wait_for(state='visible')
                            page.locator(f'a[href="/internal/editorial/{UID}"]').first.click();page.locator('#review-body').wait_for(state='visible')
                            results['research_search_and_review_form']=True
                        elif role=='reader':
                            assert context.request.get(BASE+'/api/v1/problems/'+UID).status==404
                            page.goto(BASE+'/published-problems/'+PID);page.get_by_role('heading',name='演示题：加法结合律').wait_for()
                            page.locator('a[href="/discussions/5"]').first.wait_for(state='visible');page.locator('a[href="/discussions/5"]').first.click()
                            page.locator('#post-2').get_by_role('link',name='引用讨论 5 第 1 楼').wait_for(state='visible')
                            page.locator('#post-2').get_by_role('link',name='引用讨论 5 第 1 楼').click()
                            page.locator('#post-1').wait_for(state='visible');page.locator(f'[data-catalog-backlinks] a[href="/published-problems/{PID}"]').wait_for(state='visible')
                            page.locator(f'[data-catalog-backlinks] a[href="/published-problems/{PID}"]').click()
                            page.get_by_role('heading',name='演示题：加法结合律').wait_for();page.goto(BASE+'/account/export')
                            page.locator('#export-password').wait_for(state='visible');results['public_quote_problem_and_export']=True
                        else:
                            for path in ('/staff/topics','/staff/replies'):
                                response=page.goto(BASE+path);assert response.status==200
                            assert context.request.get(BASE+'/api/v1/problems/'+UID).status==404
                            results['staff_queues_and_candidate_denial']=True
                    output.append({'viewport':width,**results})
                finally:
                    for context in contexts:
                        try:context.request.post(BASE+'/api/v1/auth/logout')
                        finally:context.close()
        finally:browser.close()
    target=Path(__file__).with_name('v6-demo-guide-result.json')
    with target.open('x',encoding='utf8') as f:json.dump(output,f,ensure_ascii=False,indent=2)
    print(json.dumps(output,ensure_ascii=False))
if __name__=='__main__':main()
