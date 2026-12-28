"""Synthetic browser path from an approved snapshot through existing topic review."""
import json
import os
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright


def main(base, db_path):
    evidence = os.environ.get('CATALOG_COMPOSE_EVIDENCE')
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            context.add_cookies([{'name':'session','value':'member-session','url':base}])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + '/published-problems/OP-1')
            page.get_by_text('发起讨论', exact=True).click()
            assert '投稿将关联当前批准快照' in page.locator('main').inner_text()
            if evidence:
                path = Path(evidence) / f'catalog-compose-entry-v3-{width}.png'
                if path.exists(): raise RuntimeError('Evidence file already exists')
                page.screenshot(path=str(path), full_page=True)
            page.get_by_role('link', name='数论', exact=True).click()
            page.get_by_role('link', name='子问题', exact=True).click()
            title = f'分页入口合成子问题 {width}'
            page.locator('[name=title]').fill(title)
            body = '这是用于演示审核与关联的合成正文。'
            page.locator('[data-editor-codemirror]').get_by_role('textbox', name='正文源码').click()
            page.keyboard.insert_text(body)
            expect(page.locator('[name=sourceMarkdown]')).to_have_value(body)
            details = page.locator('form[data-editor-draft]').evaluate("f => ({valid:f.checkValidity(), invalid:[...f.elements].filter(e=>!e.checkValidity()).map(e=>({name:e.name,message:e.validationMessage,value:e.value}))})")
            assert details['valid'], details
            submit = page.get_by_role('button', name='提交主题')
            submit.click()
            fallback = False
            try:
                page.wait_for_url(lambda url: urlsplit(url).path == '/account/posts', timeout=2500)
            except Exception:
                with sqlite3.connect(db_path) as db:
                    already_created = db.execute('SELECT 1 FROM topics WHERE title=?', (title,)).fetchone()
                if already_created:
                    raise AssertionError('Submission was stored but navigation did not complete')
                fallback = True
                submit.focus()
                submit.press('Enter')
                page.wait_for_url(lambda url: urlsplit(url).path == '/account/posts', timeout=7000)
            with sqlite3.connect(db_path) as db:
                topic_id, state = db.execute('SELECT id,state FROM topics WHERE title=?', (title,)).fetchone()
            assert state == 'pending'
            context.add_cookies([{'name':'session','value':'staff-session','url':base}])
            decision = context.request.post(base + f'/api/v1/staff/topics/{topic_id}/decision',
                headers={'X-CSRF-Token':'staff-csrf'}, data={'action':'approve','reason':'合成审核',
                    'expectedVersion':1,'intentId':f'catalog-compose-browser-{width}'})
            assert decision.status == 200, decision.text()
            context.add_cookies([{'name':'session','value':'member-session','url':base}])
            page.goto(base + '/published-problems/OP-1')
            page.get_by_label('本人已公开讨论的编号').fill(str(topic_id))
            page.get_by_role('button', name='关联讨论', exact=True).click()
            link = page.locator(f'a[href="/discussions/{topic_id}"]')
            link.wait_for(state='visible')
            link.click()
            page.locator('[data-catalog-backlinks] a[href="/published-problems/OP-1"]').wait_for(state='visible')
            assert not errors
            results.append({'width':width,'submitted_pending':True,'approved':True,'linked':True,'backlink':True,'keyboard_fallback':fallback})
            context.close()
        browser.close()
    if evidence:
        result_path = Path(evidence) / 'catalog-compose-result-v3.json'
        if result_path.exists(): raise RuntimeError('Evidence file already exists')
        result_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
