"""Verify account closure from a browser on a new synthetic database only."""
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

ROOT = Path(__file__).resolve().parents[2]
RUN = os.environ.get('CLOSURE_PRIVATE_RUN', 'v2')
if not re.fullmatch(r'v[1-9][0-9]*', RUN):
    raise ValueError('Run identifier must be v followed by a positive integer')
TARGET = ROOT.parent / '_scratch' / ('l184-closure-private-' + RUN)
EVIDENCE = Path(__file__).resolve().parent
EMAILS = ('lin.an@campus.example', 'qiao.bei@outside.example')
FILES = ('site_app/main.py', 'site_app/writes.py', 'site_app/db.py', 'site_app/social_schema.py',
         'site_app/publication_notifications.py', 'site_app/templates/closure.html', 'site_app/templates/closed.html')


def browser_check(base):
    from playwright.sync_api import sync_playwright
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
        for width, email in zip((1100, 390), EMAILS):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN')
            context.route('**/*', lambda route: route.continue_() if urlsplit(route.request.url).hostname == '127.0.0.1' else route.abort())
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + '/login')
            page.locator('input[name=email]').fill(email)
            page.locator('input[name=password]').fill('fixture-password')
            page.get_by_role('button', name='登录', exact=True).click()
            page.wait_for_url(base + '/account')
            page.goto(base + '/account/closure')
            for text in ('收藏', '主动关注', '通知', '邮箱', '密码摘要', '研究审校意见', '所有状态的帖子、楼层、附件', '历史备份不会自动清除'):
                assert text in page.locator('main').inner_text()
            dimensions = page.evaluate('({view: document.documentElement.clientWidth, page: document.documentElement.scrollWidth})')
            assert dimensions['page'] <= dimensions['view']
            screenshot = EVIDENCE / f'closure-private-{width}-{RUN}.png'
            if screenshot.exists():
                raise RuntimeError('Screenshot already exists')
            page.screenshot(path=str(screenshot), full_page=True)
            page.locator('input[name=password]').fill('fixture-password')
            page.locator('input[name=confirmation]').fill('注销社区账号')
            page.get_by_role('button', name='注销社区账号', exact=True).click()
            page.wait_for_url('**/account/closed?id=*')
            page.get_by_role('heading', name='注销已受理').wait_for()
            assert context.request.get(base + '/api/v1/me').status == 401
            assert not errors
            results.append({'width': width, 'receipt_visible': True, 'session_revoked': True,
                            'scope_disclosed': True, 'no_horizontal_overflow': True})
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
    base = f'http://127.0.0.1:{listener.getsockname()[1]}'
    os.environ.update({'SITE_ENV': 'test', 'COMMUNITY_DB': str(TARGET / 'site.sqlite'), 'DEMO_FIXTURES': '1',
                       'SESSION_SECRET': 'synthetic-closure-private', 'PUBLIC_ORIGIN': base})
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
            other = db.execute("SELECT forum_user_id FROM users WHERE handle='jiang-he'").fetchone()[0]
            topic, community = db.execute("SELECT t.id,t.community_id FROM topics t JOIN communities c ON c.id=t.community_id "
                                          "WHERE t.state='published' AND t.visibility='public' AND c.visibility='public' LIMIT 1").fetchone()
            db.execute("INSERT OR IGNORE INTO bookmark_groups(user_id,id,name,name_key,created_at) "
                       "VALUES(?,'other-guard','他人保留','other-guard','2026')", (other,))
            for email in EMAILS:
                user = db.execute('SELECT forum_user_id FROM users WHERE email=?', (email,)).fetchone()[0]
                post_id = db.execute('SELECT coalesce(max(id),0)+1 FROM posts').fetchone()[0]
                floor = db.execute('SELECT coalesce(max(post_number),0)+1 FROM posts WHERE topic_id=?', (topic,)).fetchone()[0]
                db.execute("INSERT INTO posts(id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                           "VALUES(?,?,?,?,'合成公开内容','published','2026-01-01',1)", (post_id, topic, floor, user))
                db.execute("UPDATE users SET bio='合成简介',research_areas='[\"代数\"]',campus_badge_visible=1 WHERE forum_user_id=?", (user,))
                db.execute("INSERT INTO bookmark_groups(user_id,id,name,name_key,created_at) VALUES(?,'closure-test','本人收藏','closure-test','2026')", (user,))
                db.execute("INSERT INTO topic_bookmarks(user_id,topic_id,group_id,created_at) VALUES(?,?,'closure-test','2026')", (user, topic))
                db.execute("INSERT OR IGNORE INTO community_follows(user_id,community_id,created_at) VALUES(?,?,'2026')", (user, community))
                db.execute("INSERT OR IGNORE INTO user_follows(user_id,target_id,created_at) VALUES(?,?,'2026')", (user, other))
                db.execute("INSERT OR IGNORE INTO user_follows(user_id,target_id,created_at) VALUES(?,?,'2026')", (other, user))
                db.execute('INSERT OR IGNORE INTO likes(user_id,topic_id,post_number) VALUES(?,?,?)', (user, topic, floor))
                db.execute("INSERT INTO notifications(id,user_id,body,created_at,kind) VALUES(?,?,'合成通知','2026','system')", ('close-' + user, user))
                db.execute('INSERT OR IGNORE INTO blocks(blocker_id,blocked_id) VALUES(?,?)', (user, other))
                db.execute('INSERT OR REPLACE INTO user_avatars(user_id,content,version) VALUES(?,?,1)', (user, b'synthetic'))
        result = subprocess.run([r'C:\Python313\python.exe', str(Path(__file__).resolve()), '--browser', base],
                                cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=120,
                                env={**os.environ, 'PYTHONUTF8': '1'})
        if result.returncode:
            raise RuntimeError('Browser check failed:\n' + result.stderr[-8000:])
        with sqlite3.connect(TARGET / 'site.sqlite') as db:
            for email in EMAILS:
                user, closed, bio, areas, roles, email_retained, digest = db.execute(
                    'SELECT forum_user_id,closed,bio,research_areas,roles,email,password_hash FROM users WHERE email=?', (email,)).fetchone()
                assert (closed, bio, areas, roles) == (1, '', '[]', '[]') and email_retained and digest
                for table, col in (('topic_bookmarks', 'user_id'), ('bookmark_groups', 'user_id'),
                                   ('community_follows', 'user_id'), ('user_follows', 'user_id'),
                                   ('likes', 'user_id'), ('notifications', 'user_id'), ('blocks', 'blocker_id')):
                    assert db.execute(f'SELECT count(*) FROM {table} WHERE {col}=?', (user,)).fetchone()[0] == 0
                assert db.execute("SELECT count(*) FROM posts WHERE author_id=? AND source_markdown='合成公开内容'", (user,)).fetchone()[0] == 1
                assert db.execute('SELECT count(*) FROM user_follows WHERE user_id=? AND target_id=?', (other, user)).fetchone()[0] == 1
                assert db.execute('SELECT content FROM user_avatars WHERE user_id=?', (user,)).fetchone()[0] is None
            assert db.execute("SELECT count(*) FROM bookmark_groups WHERE user_id=? AND id='other-guard'", (other,)).fetchone()[0] == 1
        after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
        if before != after:
            raise RuntimeError('Application code changed during browser check')
        record = json.loads(result.stdout)
        record.update({'own_private_activity_removed': True, 'other_person_data_preserved': True,
                       'public_posts_and_identity_retained': True, 'source_sha256': before})
        with (EVIDENCE / f'closure-private-{RUN}-result.json').open('x', encoding='utf-8') as out:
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
