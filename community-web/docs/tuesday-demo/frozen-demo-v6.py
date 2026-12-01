"""Prepare or serve a separate loopback demo from the verified FT snapshot."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = ROOT / '_scratch/l184-web-frozen-v6'
FROZEN = SNAPSHOT / 'community-web'
PARENT = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo'
SOURCE = PARENT / 'L184-tuesday-demo/demo-restore-v2'
TARGET = PARENT / 'L184-guarded-demo-v6'
HOST = '127.0.0.5'
PORT = 18969


def hashes(path: Path) -> dict[str, str]:
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob('*')) if p.is_file()
            and '__pycache__' not in p.parts and '.venv' not in p.parts and p.suffix != '.pyc'}


def verified_snapshot() -> dict[str, str]:
    if not (SNAPSHOT / 'result-rerun.json').is_file():
        raise RuntimeError('Full frozen regression is still pending')
    result = json.loads((SNAPSHOT / 'result-rerun.json').read_text(encoding='utf-8'))
    if result.get('exit_code') != 0 or result.get('snapshot_unchanged') is not True:
        raise RuntimeError('Full frozen regression has not passed unchanged')
    manifest = json.loads((SNAPSHOT / 'manifest-before.json').read_text(encoding='utf-8'))
    expected = {key.removeprefix('community-web/'): value for key, value in manifest.items()
                if key.startswith('community-web/')}
    if hashes(FROZEN) != expected:
        raise RuntimeError('Frozen test snapshot differs from the tested manifest')
    return {key.removeprefix('site_app/'): value for key, value in expected.items()
            if key.startswith('site_app/')}


def check_runtime() -> None:
    manifest = json.loads((SNAPSHOT / 'manifest-before.json').read_text(encoding='utf-8'))
    for name in ('pyproject.toml', 'uv.lock'):
        if hashlib.sha256((FROZEN / name).read_bytes()).hexdigest() != manifest.get('community-web/' + name):
            raise RuntimeError('Tested dependency configuration changed')
    uv = shutil.which('uv')
    if not uv:
        raise RuntimeError('uv is required to check the tested environment')
    env = os.environ.copy()
    for key in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'UV_PROJECT_ENVIRONMENT'):
        env.pop(key, None)
    subprocess.run([uv, 'sync', '--locked', '--offline', '--check'], cwd=FROZEN,
                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=60)


def prepare() -> None:
    expected = verified_snapshot()
    check_runtime()
    source = SOURCE.resolve(strict=True)
    target = TARGET.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise RuntimeError('Source and target must be separate')
    sys.path.insert(0, str(FROZEN))
    from site_app.db import hash_password
    from site_app.research_backup_l188 import verify
    verify(source)
    target.mkdir(exist_ok=False)
    code = target / 'code'
    code.mkdir()
    shutil.copytree(FROZEN / 'site_app', code / 'site_app',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    if hashes(code / 'site_app') != expected:
        raise RuntimeError('Copied code differs from the tested snapshot')
    (target / 'code-sha256.json').write_text(json.dumps(expected, sort_keys=True, indent=2), encoding='utf-8')
    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        with closing(sqlite3.connect((source / name).as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(target / name)) as copy:
                original.backup(copy)
    accounts = {'demo-author': ['archive_editor'], 'demo-reader': [], 'demo-reviewer': ['archive_editor'],
                'demo-staff': ['staff'], 'demo-outsider': [], 'demo-unverified': []}
    password, secret = secrets.token_urlsafe(20), secrets.token_urlsafe(48)
    with sqlite3.connect(target / 'site.sqlite') as db:
        if {row[0] for row in db.execute('SELECT handle FROM users')} != set(accounts):
            raise RuntimeError('Unexpected accounts in the restored bundle')
        db.execute('DELETE FROM sessions')
        db.execute('UPDATE email_tokens SET consumed=1')
        for handle, roles in accounts.items():
            db.execute('UPDATE users SET password_hash=?, roles=? WHERE handle=?',
                       (hash_password(password, secrets.token_hex(16)), json.dumps(roles), handle))
        if db.execute("SELECT topic_premod,reply_premod FROM communities WHERE slug='research-problems'").fetchone() != (1, 1):
            raise RuntimeError('Expected moderation settings are absent')
        if db.execute('SELECT COUNT(*) FROM research_meta').fetchone()[0] != 12786:
            raise RuntimeError('Unexpected research index count')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('Copied site database failed integrity check')
    subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe', 'req', '-x509', '-newkey', 'rsa:2048',
                    '-nodes', '-days', '14', '-keyout', str(target / 'localhost-key.pem'),
                    '-out', str(target / 'localhost-cert.pem'), '-subj', '/CN=' + HOST,
                    '-addext', 'subjectAltName=IP:' + HOST], check=True, capture_output=True)
    subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe', 'req', '-x509', '-newkey', 'rsa:2048',
                    '-nodes', '-days', '14', '-keyout', str(target / 'prototype-key.pem'),
                    '-out', str(target / 'prototype-cert.pem'), '-subj', '/CN=127.0.0.1',
                    '-addext', 'subjectAltName=IP:127.0.0.1'], check=True, capture_output=True)
    (target / 'local-credentials.json').write_text(json.dumps(
        {'password': password, 'session_secret': secret,
         'accounts': [{'email': handle + '@example.invalid', 'roles': roles} for handle, roles in accounts.items()]},
        ensure_ascii=False, indent=2), encoding='utf-8')
    print('Prepared separate demo:', target)


def serve() -> None:
    import uvicorn
    check_runtime()
    target = TARGET.resolve(strict=True)
    source = target / 'code' / 'site_app'
    manifest = json.loads((target / 'code-sha256.json').read_text(encoding='utf-8'))
    if hashes(source) != manifest:
        raise RuntimeError('Demo code differs from its tested manifest')
    private = json.loads((target / 'local-credentials.json').read_text(encoding='utf-8'))
    for key in list(os.environ):
        if key.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_', 'PUBLIC_RESEARCH_')):
            os.environ.pop(key, None)
    os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'PROBLEM_RESEARCH_ACCESS': 'campus',
        'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'COMMUNITY_DB': str(target / 'site.sqlite'),
        'PROBLEM_EDITORIAL_DB': str(target / 'editorial.sqlite'), 'PROBLEM_METADATA_DB': str(target / 'metadata.sqlite'),
        'PROBLEM_REVIEW_DB': str(target / 'reviews.sqlite'), 'SESSION_SECRET': private['session_secret'],
        'PUBLIC_ORIGIN': f'https://{HOST}:{PORT}', 'PUBLIC_RESEARCH_EXPERIMENT': '1',
        'PUBLIC_RESEARCH_PORT': '18970', 'PUBLIC_RESEARCH_CA_FILE': str(target / 'prototype-cert.pem')})
    sys.path.insert(0, str(target / 'code'))
    from site_app.internal_archive import app
    uvicorn.run(app, host=HOST, port=PORT, ssl_certfile=str(target / 'localhost-cert.pem'),
                ssl_keyfile=str(target / 'localhost-key.pem'), proxy_headers=False, access_log=False, log_level='warning')


if __name__ == '__main__':
    if sys.argv[1:] == ['prepare']:
        prepare()
    elif sys.argv[1:] == ['serve']:
        serve()
    else:
        raise SystemExit('Usage: frozen-demo-v6.py prepare|serve')
