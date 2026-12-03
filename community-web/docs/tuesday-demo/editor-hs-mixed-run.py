"""HS-B synthetic editor acceptance. Run with community-web/.venv/Scripts/python.exe.

Creates a fresh SQLite database and random session, binds only an ephemeral
loopback socket, runs Chrome through the separately installed Playwright Python,
and always stops its server. No passwords, fixture seeding or existing DB reads.
"""
import argparse
import asyncio
from contextlib import closing
from datetime import datetime, timedelta, timezone
import gc
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

WEB = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SOURCES = (
    'site_app/static/editor-draft.js', 'site_app/static/editor-math.js',
    'site_app/static/editor-emoji.js', 'site_app/static/content-preview.js',
    'site_app/static/file-upload.js', 'site_app/static/formula-live.js',
    'site_app/templates/editor_draft.html', 'site_app/templates/editor_math.html',
    'site_app/templates/compose.html', 'site_app/templates/reply.html',
    'site_app/templates/image_upload.html', 'site_app/static/editor-workspace.css',
    'site_app/static/site.css',
)


def hashes():
    return {name: hashlib.sha256((WEB / name).read_bytes()).hexdigest()
            for name in SOURCES if (WEB / name).is_file()}


def seed(db_path, token):
    """Populate a caller-initialized fresh schema with one synthetic author/session/community."""
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("INSERT INTO users (forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified) VALUES (?,?,?,?,?,1,1)",
                   ('hs-author', 'hs-synthetic-author', 'hs-synthetic@example.invalid',
                    'disabled-no-password-login', 'HS合成作者'))
        expiry = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        db.execute('INSERT INTO sessions (token,forum_user_id,generation,csrf,expires_at) VALUES (?,?,1,?,?)',
                   (token, 'hs-author', secrets.token_urlsafe(32), expiry))
        db.execute("INSERT INTO communities (id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod) VALUES ('hs','hs-synthetic','HS','HS合成混排','仅用于编辑器合成验收',771,'public',0,0)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser-python', default=r'C:\Python313\python.exe')
    parser.add_argument('--chrome', default=r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    args = parser.parse_args()
    run_id = secrets.token_hex(4)
    result_path = OUT / f'editor-hs-mixed-{run_id}-result.json'
    before = hashes()
    result = {'run_id': run_id, 'started_utc': datetime.now(timezone.utc).isoformat(),
              'scope': 'fresh synthetic SQLite; no active demo, credentials or fixture seed',
              'ime_limit': 'composition events are simulated, not a real OS IME',
              'viewports': [1100, 390], 'source_sha256_before': before,
              'acceptance_sha256': {name: hashlib.sha256((OUT / name).read_bytes()).hexdigest()
                                    for name in ('editor-hs-mixed-run.py', 'editor-hs-mixed-browser.py')}}
    # Prevent optional research, pilot or database settings leaking into this process.
    for key in list(os.environ):
        if key.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_', 'PUBLIC_RESEARCH_', 'PUBLIC_CATALOG_', 'RESEARCH_')):
            os.environ.pop(key, None)
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix='editor-hs-mixed-', ignore_cleanup_errors=True) as directory:
        db_path = Path(directory) / 'synthetic.sqlite'
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(('127.0.0.1', 0))
        listener.listen(128)
        base = f'http://127.0.0.1:{listener.getsockname()[1]}'
        os.environ.update(SITE_ENV='test', DEMO_FIXTURES='0', COMMUNITY_DB=str(db_path),
                          SESSION_SECRET=secrets.token_urlsafe(40), PUBLIC_ORIGIN=base)
        sys.path.insert(0, str(WEB))
        import uvicorn
        from site_app.config import Settings
        from site_app.main import create_app
        if os.name == 'nt':
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        app = create_app(Settings('test', db_path, False, secrets.token_urlsafe(40), base))
        server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', log_level='error',
                                               lifespan='on', ws='none', loop='none',
                                               proxy_headers=False, access_log=False))
        thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 25
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                threading.Event().wait(.05)
            if not server.started:
                raise RuntimeError('Synthetic server did not start')
            token = secrets.token_urlsafe(40)
            seed(db_path, token)
            print(f'HS-B synthetic loopback ready: {base}; lifetime limited to this run', flush=True)
            result['loopback_origin'] = base
            env = {k: v for k, v in os.environ.items() if k in {
                'SystemRoot', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'LOCALAPPDATA',
                'APPDATA', 'USERPROFILE', 'PATH', 'PATHEXT', 'COMSPEC'}}
            env.update(HS_BASE=base, HS_TOKEN=token, HS_RUN=run_id, HS_OUT=str(OUT),
                       HS_CHROME=args.chrome, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
            child = subprocess.run([args.browser_python, '-X', 'utf8', '-B', str(OUT / 'editor-hs-mixed-browser.py')],
                                   env=env, capture_output=True, text=True, encoding='utf-8', timeout=240)
            if child.returncode:
                result['browser_error'] = child.stderr[-6000:]
            else:
                result['browser'] = json.loads(child.stdout)
            with closing(sqlite3.connect(db_path)) as db:
                result['synthetic_storage'] = {
                    'user_count': db.execute('SELECT COUNT(*) FROM users').fetchone()[0],
                    'topic_count': db.execute('SELECT COUNT(*) FROM topics').fetchone()[0],
                    'post_count': db.execute('SELECT COUNT(*) FROM posts').fetchone()[0],
                    'published_attachment_count': db.execute("SELECT COUNT(*) FROM attachments WHERE state='published'").fetchone()[0],
                    'published_attachment_bytes': db.execute("SELECT COALESCE(SUM(LENGTH(content)),0) FROM attachments WHERE state='published'").fetchone()[0],
                    'integrity_check': db.execute('PRAGMA integrity_check').fetchone()[0]}
        except Exception as error:
            result['runner_error'] = f'{type(error).__name__}: {error}'
        finally:
            server.should_exit = True
            thread.join(timeout=20)
            listener.close()
            result['server_stopped'] = not thread.is_alive()
            gc.collect()
    result['temporary_database_removed'] = not Path(directory).exists()
    after = hashes()
    result['source_sha256_after'] = after
    result['concurrent_source_changes'] = [name for name in sorted(set(before) | set(after))
                                           if before.get(name) != after.get(name)]
    result['source_stable'] = before == after
    cases = result.get('browser', {}).get('cases', [])
    result['passed'] = bool(cases) and all(case['passed'] for case in cases) and result['server_stopped'] and result['temporary_database_removed'] and result['source_stable']
    with result_path.open('x', encoding='utf-8') as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps({'result': str(result_path), 'passed': result['passed'],
                      'cases': [{'width': c['width'], 'passed': c['passed'], 'failures': c['failures']} for c in cases]}, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
