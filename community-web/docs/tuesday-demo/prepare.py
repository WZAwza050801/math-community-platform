"""Prepare an independent local demonstration from a verified L188 backup.

Run once from community-web: python docs/tuesday-demo/prepare.py BACKUP NEW_ACTIVE_DIR
Never pass a live database or an existing directory as the destination.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys

from site_app.db import hash_password, init_db
from site_app.research_backup_l188 import verify
from site_app.research_bootstrap_l188 import bootstrap


def prepare(bundle: Path, active: Path) -> None:
    bundle = bundle.resolve(strict=True)
    active = active.resolve()
    if active == bundle or bundle in active.parents or active in bundle.parents:
        raise ValueError('Source and destination must be separate directories')
    verify(bundle)
    active.mkdir(parents=False, exist_ok=False)
    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        with sqlite3.connect((bundle / name).as_uri() + '?mode=ro', uri=True) as src:
            with sqlite3.connect(active / name) as dst:
                src.backup(dst)
    site = active / 'site.sqlite'
    init_db(site)
    bootstrap(site)
    password = secrets.token_urlsafe(18)
    session_secret = secrets.token_urlsafe(48)
    accounts = [
        ('demo-author', '演示作者', True, True, []),
        ('demo-reader', '演示读者', True, True, []),
        ('demo-reviewer', '演示审校', True, True, ['archive_editor']),
        ('demo-staff', '演示站务', True, True, ['staff', 'archive_editor']),
        ('demo-outsider', '演示非校内', False, True, []),
        ('demo-unverified', '演示未验证', True, False, []),
    ]
    with sqlite3.connect(site) as db:
        if db.execute('SELECT count(*) FROM users').fetchone()[0] or db.execute('SELECT count(*) FROM sessions').fetchone()[0]:
            raise ValueError('The selected source contains user or session data; do not use it as a demo fixture')
        for ident, nickname, eligible, verified, roles in accounts:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                         campus_eligible,email_verified,roles) VALUES(?,?,?,?,?,?,?,?)''',
                       (ident, ident, ident + '@example.invalid', hash_password(password, secrets.token_hex(16)),
                        nickname, int(eligible), int(verified), json.dumps(roles)))
        db.execute("UPDATE communities SET topic_premod=1,reply_premod=1 WHERE id='research-problems-l188'")
    openssl = Path(r'C:\DevToolchain\Git\usr\bin\openssl.exe')
    if not openssl.is_file():
        raise RuntimeError('OpenSSL is required to create a local-only testing certificate')
    subprocess.run([str(openssl), 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '14',
                    '-keyout', str(active / 'localhost-key.pem'), '-out', str(active / 'localhost-cert.pem'),
                    '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    private = {'password': password, 'session_secret': session_secret,
               'accounts': [{'email': item[0] + '@example.invalid', 'label': item[1]} for item in accounts]}
    with (active / 'local-credentials.json').open('x', encoding='utf-8') as output:
        json.dump(private, output, ensure_ascii=False, indent=2)
    print('Prepared independent demo copy:', active)
    print('Local demo accounts and generated password:', active / 'local-credentials.json')
    print('Self-signed TLS is for this computer only.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
