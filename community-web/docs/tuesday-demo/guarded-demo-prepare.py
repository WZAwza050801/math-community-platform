"""Create the isolated, loopback-only guarded demo without overwriting anything."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess

from site_app.db import hash_password
from site_app.research_backup_l188 import verify


def hashes(root):
    return {str(path.relative_to(root)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob('*')) if path.is_file() and '__pycache__' not in path.parts
            and path.suffix != '.pyc'}


def main():
    web = Path(__file__).resolve().parents[2]
    parent = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo'
    source = (parent / 'L184-tuesday-demo/demo-restore-v2').resolve(strict=True)
    target = (parent / 'L184-guarded-demo-v1').resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('Source and target must be separate')
    verify(source)
    before = hashes(web / 'site_app')
    target.mkdir(exist_ok=False)
    code = target / 'code'
    code.mkdir()
    shutil.copytree(web / 'site_app', code / 'site_app', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    if hashes(web / 'site_app') != before or hashes(code / 'site_app') != before:
        raise RuntimeError('Source changed during copy; do not start this demo')
    with (target / 'code-sha256.json').open('x', encoding='utf-8') as out:
        json.dump(before, out, ensure_ascii=False, sort_keys=True, indent=2)
    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        with closing(sqlite3.connect((source / name).as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(target / name)) as copy:
                original.backup(copy)
    accounts = {
        'demo-author': ['archive_editor'], 'demo-reader': [], 'demo-reviewer': ['archive_editor'],
        'demo-staff': ['staff'], 'demo-outsider': [], 'demo-unverified': [],
    }
    password, secret = secrets.token_urlsafe(20), secrets.token_urlsafe(48)
    with sqlite3.connect(target / 'site.sqlite') as db:
        found = {row[0] for row in db.execute('SELECT handle FROM users')}
        if found != set(accounts):
            raise RuntimeError('Unexpected accounts in restored bundle; demo setup stopped')
        db.execute('DELETE FROM sessions')
        db.execute('UPDATE email_tokens SET consumed=1')
        for handle, roles in accounts.items():
            db.execute('UPDATE users SET password_hash=?, roles=? WHERE handle=?',
                       (hash_password(password, secrets.token_hex(16)), json.dumps(roles), handle))
        community = db.execute("SELECT topic_premod,reply_premod FROM communities WHERE slug='research-problems'").fetchone()
        if community != (1, 1):
            raise RuntimeError('Expected moderation settings are absent; demo setup stopped')
        if db.execute('SELECT COUNT(*) FROM research_meta').fetchone()[0] != 12786:
            raise RuntimeError('Unexpected research index count; demo setup stopped')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('Copied site database failed integrity check')
    subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe', 'req', '-x509', '-newkey', 'rsa:2048',
                    '-nodes', '-days', '14', '-keyout', str(target / 'localhost-key.pem'),
                    '-out', str(target / 'localhost-cert.pem'), '-subj', '/CN=127.0.0.2',
                    '-addext', 'subjectAltName=IP:127.0.0.2'], check=True, capture_output=True)
    with (target / 'local-credentials.json').open('x', encoding='utf-8') as out:
        json.dump({'password': password, 'session_secret': secret,
                   'accounts': [{'email': handle + '@example.invalid', 'roles': roles}
                                for handle, roles in accounts.items()]}, out, ensure_ascii=False, indent=2)
    print('Prepared guarded local demo at', target)
    print('Local credential file:', target / 'local-credentials.json')


if __name__ == '__main__':
    main()
