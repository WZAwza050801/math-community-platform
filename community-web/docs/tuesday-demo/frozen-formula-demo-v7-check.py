"""Read-only checks of isolated v7; credentials stay in memory."""
import json,os
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from playwright.sync_api import sync_playwright
BASE='https://127.0.0.6:18971';DEMO=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-formula-demo-v7'
PASSWORD=json.loads((DEMO/'local-credentials.json').read_text(encoding='utf8'))['password']

def main():
    out={'roles':{},'browser':[]}
    with httpx.Client(base_url=BASE,verify=str(DEMO/'localhost-cert.pem'),trust_env=False,timeout=30) as client:
        assert client.get('/health/live').status_code==200
        assert client.get('/api/v1/problems/op-2026-001622').status_code==401
        for role in ('reviewer','reader','staff'):
            r=client.post('/api/v1/auth/login',json={'email':f'demo-{role}@example.invalid','password':PASSWORD});assert r.status_code==200
            try:
                candidate=client.get('/api/v1/problems/op-2026-001622')
                assert candidate.status_code==(200 if role=='reviewer' else 404)
                public=client.get('/api/v1/published-problems/OP-000001')
                assert public.status_code==200 and public.json()['identity']['title']=='演示题：加法结合律'
                assert 'no-store' in public.headers.get('cache-control','')
                out['roles'][role]='passed'
            finally:assert client.post('/api/v1/auth/logout').status_code==200
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True)
        try:
            for width in (1100,390):
                ctx=browser.new_context(ignore_https_errors=True,viewport={'width':width,'height':844},locale='zh-CN')
                ctx.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.6' else route.abort())
                try:
                    page=ctx.new_page();page.set_default_timeout(25000);errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
                    page.goto(BASE+'/login');page.locator('[name=email]').fill('demo-reader@example.invalid');page.locator('[name=password]').fill(PASSWORD);page.get_by_role('button',name='登录',exact=True).click();page.wait_for_url(BASE+'/account')
                    page.goto(BASE+'/published-problems/OP-000001');page.get_by_role('heading',name='演示题：加法结合律').wait_for();page.locator('.problem-section .katex').first.wait_for()
                    page.locator('a[href="/discussions/5"]').first.click();page.locator('#post-2').get_by_role('link',name='引用讨论 5 第 1 楼').click();page.locator('#post-1').wait_for()
                    page.locator('[data-catalog-backlinks] a[href="/published-problems/OP-000001"]').click();page.get_by_role('heading',name='演示题：加法结合律').wait_for()
                    assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
                    assert not errors,errors
                    image=Path(__file__).with_name(f'frozen-formula-demo-v7-{width}.png')
                    if image.exists():raise RuntimeError('screenshot already exists')
                    page.screenshot(path=str(image),full_page=True)
                    out['browser'].append({'width':width,'math_rendered':True,'quote_origin_and_problem_backlink':True,'no_overflow':True,'page_errors':0})
                finally:ctx.request.post(BASE+'/api/v1/auth/logout');ctx.close()
        finally:browser.close()
    result=Path(__file__).with_name('frozen-formula-demo-v7-result.json')
    with result.open('x',encoding='utf8') as f:json.dump(out,f,ensure_ascii=False,indent=2)
    print(json.dumps(out,ensure_ascii=False))
if __name__=='__main__':main()
