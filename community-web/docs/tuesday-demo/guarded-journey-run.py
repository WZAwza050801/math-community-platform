"""Run one isolated HTTPS browser journey against a copied verified v53 bundle.

The source is verified and opened read-only; the new target must not exist.
The service binds to loopback and is shut down even if the browser fails.
"""
from contextlib import closing
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import subprocess
import threading
import time

import uvicorn
from site_app.db import hash_password
from site_app.research_backup_l188 import verify


def main():
    web = Path(__file__).resolve().parents[2]
    source = (Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo/demo-restore-v2').resolve(strict=True)
    run = os.environ.get('GUARDED_JOURNEY_RUN', 'v1')
    if not re.fullmatch(r'v[1-9][0-9]*', run):
        raise ValueError('Run identifier must be v followed by a positive integer')
    target = (Path(r'D:\数学研究平台开发\_scratch') / ('l184-guarded-journey-' + run)).resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('Source and target must be separate')
    verify(source)
    target.mkdir(exist_ok=False)
    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        with closing(sqlite3.connect((source / name).as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(target / name)) as copy:
                original.backup(copy)

    password = secrets.token_urlsafe(20)
    with sqlite3.connect(target / 'site.sqlite') as db:
        for handle, roles in [('journey-reviewer', ['archive_editor']), ('journey-member', []),
                              ('journey-staff', ['staff'])]:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                       campus_eligible,email_verified,roles) VALUES(?,?,?,?,?,1,1,?)''',
                       (handle, handle, handle + '@example.invalid', hash_password(password, secrets.token_hex(16)),
                        handle, json.dumps(roles)))
    cert, key = target / 'localhost-cert.pem', target / 'localhost-key.pem'
    subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe', 'req', '-x509', '-newkey', 'rsa:2048',
                    '-nodes', '-days', '1', '-keyout', str(key), '-out', str(cert), '-subj', '/CN=127.0.0.1',
                    '-addext', 'subjectAltName=IP:127.0.0.1'], check=True, capture_output=True)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(128)
    base = f'https://127.0.0.1:{listener.getsockname()[1]}'
    os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'PROBLEM_RESEARCH_ACCESS': 'campus',
                       'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'COMMUNITY_DB': str(target / 'site.sqlite'),
                       'PROBLEM_EDITORIAL_DB': str(target / 'editorial.sqlite'),
                       'PROBLEM_METADATA_DB': str(target / 'metadata.sqlite'),
                       'PROBLEM_REVIEW_DB': str(target / 'reviews.sqlite'),
                       'SESSION_SECRET': secrets.token_urlsafe(48), 'PUBLIC_ORIGIN': base})
    for name in ('PILOT_SMTP_HOST', 'PILOT_SMTP_FROM', 'PILOT_SMTP_AUTHORIZATION', 'PILOT_EMAIL_DOMAINS',
                 'PROBLEM_BODY_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB'):
        os.environ.pop(name, None)
    from site_app.internal_archive import app

    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    config = uvicorn.Config(app, host='127.0.0.1', log_level='error', lifespan='on', ws='none', loop='none',
                            ssl_certfile=str(cert), ssl_keyfile=str(key), proxy_headers=False, access_log=False,
                            timeout_graceful_shutdown=5)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            threading.Event().wait(.05)
        if not server.started:
            raise RuntimeError('Isolated HTTPS server did not start')
        env = {**os.environ, 'GUARDED_JOURNEY_PASSWORD': password, 'GUARDED_JOURNEY_BASE': base,
               'GUARDED_JOURNEY_TARGET': str(target), 'GUARDED_JOURNEY_EVIDENCE': str(Path(__file__).parent),
               'GUARDED_JOURNEY_RUN': run, 'PYTHONUTF8': '1'}
        result = subprocess.run([r'C:\Python313\python.exe', str(Path(__file__).with_name('guarded-journey-browser.py'))],
                                cwd=web, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
        if result.returncode:
            raise RuntimeError('Browser journey failed:\n' + result.stderr[-10000:])
        observations = json.loads(result.stdout)
        with sqlite3.connect(target / 'reviews.sqlite') as db:
            for item in observations['widths']:
                note = db.execute('SELECT source_hash,draft_revision FROM research_reviews WHERE uid=? AND body=?',
                    ('op-2026-001622', item['review_marker'])).fetchone()
                if not note or note[0] != item.pop('source_hash') or note[1] != item.pop('revision'):
                    raise AssertionError('Review was not bound to the shown source and revision')
                item.pop('review_marker')
        observations['source_bundle'] = 'verified-v53-restore-v2'
        observations['mode'] = 'isolated HTTPS, research-role guard enabled'
        observations['source_sha256'] = {name: hashlib.sha256((web / name).read_bytes()).hexdigest()
            for name in ('site_app/main.py', 'site_app/internal_archive.py', 'site_app/writes.py',
                         'site_app/research_access_l184.py', 'site_app/templates/problem.html')}
        receipt = Path(__file__).with_name(f'guarded-journey-{run}-result.json')
        with receipt.open('x', encoding='utf-8') as out:
            json.dump(observations, out, ensure_ascii=False, indent=2)
        print(json.dumps(observations, ensure_ascii=False))
    finally:
        server.should_exit = True
        thread.join(timeout=20)
        listener.close()
        if thread.is_alive():
            raise RuntimeError('Isolated HTTPS server did not stop')


if __name__ == '__main__':
    main()
