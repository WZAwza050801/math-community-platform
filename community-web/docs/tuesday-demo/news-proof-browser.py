"""Exercise original news-draft export in an isolated synthetic browser session."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[2]
RUN = os.environ.get('NEWS_PROOF_RUN', 'v1')
if not re.fullmatch(r'v[1-9][0-9]*', RUN):
    raise ValueError('Run identifier must be v followed by a positive integer')
TARGET = ROOT.parent / '_scratch' / ('l184-news-proof-browser-' + RUN)
EVIDENCE = Path(__file__).resolve().parent
FILES = ('site_app/main.py', 'site_app/writes.py', 'site_app/account_export.py',
         'site_app/read_api.py', 'site_app/reply_visibility.py', 'site_app/templates/account_export.html')


def browser_check(base):
    from playwright.sync_api import sync_playwright
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width in (1100, 390):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + '/login')
            page.locator('input[name=email]').fill('lin.an@campus.example')
            page.locator('input[name=password]').fill('fixture-password')
            page.get_by_role('button', name='登录', exact=True).click()
            page.wait_for_url(base + '/account')
            marker = f'本人新闻原稿-{width}'
            submission = context.request.post(base + '/api/v1/news/submissions', data={
                'title': marker, 'summary': '测试摘要', 'body': marker,
                'sourceName': '测试来源', 'sourceUrl': f'https://example.invalid/news-{width}',
                'intentId': f'news-proof-browser-{width}'})
            assert submission.status == 200 and not submission.json()['duplicate']
            page.goto(base + '/account/export')
            page.get_by_text('新闻投稿仅包含有本人非重复投稿回执', exact=False).wait_for(state='visible')
            checkbox = page.get_by_role('checkbox', name='同时打包符合条件的附件（ZIP）')
            checkbox.wait_for()
            dimensions = page.evaluate('({view: document.documentElement.clientWidth, page: document.documentElement.scrollWidth})')
            assert dimensions['page'] <= dimensions['view']
            screenshot = EVIDENCE / f'news-proof-{width}-{RUN}.png'
            if screenshot.exists():
                raise RuntimeError('Screenshot already exists')
            page.screenshot(path=str(screenshot), full_page=True)
            page.get_by_label('请重新输入当前账号密码').fill('fixture-password')
            checkbox.check()
            with page.expect_download() as result:
                page.get_by_role('button', name='下载当前账号的数据').click()
            download = result.value
            assert download.suggested_filename == 'community-data.zip' and not download.failure()
            with zipfile.ZipFile(download.path()) as archive:
                aid = 'file-' + 'a' * 32
                assert set(archive.namelist()) == {'community-data.json', 'attachments/' + aid}
                assert archive.read('attachments/' + aid) == '合成附件'.encode()
                exported = json.loads(archive.read('community-data.json'))
                assert exported['scope']['profile']['email'] == 'lin.an@campus.example'
                assert exported['scope']['attachment_files'][0]['name'] == 'sample.txt'
                assert any(item['body'] == marker and item['content_integrity'] == 'verified'
                           for item in exported['scope']['original_news_drafts'])
                assert 'news_submissions' in exported['omitted']
            download.delete()
            assert not errors
            results.append({'width': width, 'zip_downloaded': True, 'own_news_draft_verified': True, 'own_attachment_verified': True,
                            'no_horizontal_overflow': True})
            context.close()
        browser.close()
    print(json.dumps({'browser': 'Chrome headless', 'widths': results}, ensure_ascii=False))


def main():
    TARGET.mkdir(parents=True, exist_ok=False)
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    for key in list(os.environ):
        if key.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_')):
            os.environ.pop(key, None)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    os.environ.update({'SITE_ENV': 'test', 'COMMUNITY_DB': str(TARGET / 'site.sqlite'), 'DEMO_FIXTURES': '1',
                       'SESSION_SECRET': 'synthetic-attachment-export', 'PUBLIC_ORIGIN': base})
    from site_app.main import create_app
    import uvicorn
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    server = uvicorn.Server(uvicorn.Config(create_app(), host='127.0.0.1', loop='none', ws='none',
                                          log_level='error', access_log=False, timeout_graceful_shutdown=5))
    thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            threading.Event().wait(.05)
        if not server.started:
            raise RuntimeError('Synthetic server did not start')
        with sqlite3.connect(TARGET / 'site.sqlite') as db:
            user = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
            post = db.execute('SELECT topic_id,post_number FROM posts WHERE author_id=? LIMIT 1', (user,)).fetchone()
            assert post
            db.execute("UPDATE posts SET state='published' WHERE topic_id=? AND post_number=?", post)
            db.execute("UPDATE topics SET state='published',visibility='public' WHERE id=?", (post[0],))
            db.execute("UPDATE communities SET visibility='public' WHERE id=(SELECT community_id FROM topics WHERE id=?)", (post[0],))
            aid = 'file-' + 'a' * 32
            db.execute("INSERT INTO attachments(id,topic_id,post_number,name,media_type,content,state) "
                       "VALUES(?,?,?,'sample.txt','text/plain',?,'published')", (aid, *post, '合成附件'.encode()))
            db.execute("INSERT INTO attachment_uploads(id,actor_id,intent_id,body_hash,content,name,media_type,created_at,expires_at,consumed_topic,consumed_post) "
                       "VALUES(?,?,?,'hash',NULL,'sample.txt','text/plain','2026-01-01','2027-01-01',?,?)",
                       (aid, user, 'synthetic-export', *post))
        result = subprocess.run([r'C:\Python313\python.exe', str(Path(__file__).resolve()), '--browser', base],
                                cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=120,
                                env={**os.environ, 'PYTHONUTF8': '1'})
        if result.returncode:
            raise RuntimeError('Browser check failed:\n' + result.stderr[-8000:])
        after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
        if before != after:
            raise RuntimeError('Application code changed during browser check')
        record = json.loads(result.stdout)
        record['source_sha256'] = before
        with (EVIDENCE / f'news-proof-{RUN}-result.json').open('x', encoding='utf-8') as out:
            json.dump(record, out, ensure_ascii=False, indent=2)
        print(json.dumps(record, ensure_ascii=False))
    finally:
        server.should_exit = True
        thread.join(timeout=20)
        listener.close()
        if thread.is_alive():
            raise RuntimeError('Synthetic server did not stop')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--browser']:
        browser_check(sys.argv[2])
    else:
        main()
