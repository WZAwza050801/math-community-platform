"""Launch a disposable loopback-only browser test with a synthetic trusted proxy."""
from __future__ import annotations

import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import tempfile

from site_app.db import hash_password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build_dir', type=Path)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    build, manifest = args.build_dir.resolve(strict=True), args.manifest.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='campus-browser-') as temporary:
        index = Path(temporary) / 'index.sqlite'
        shutil.copy2(build / 'index.sqlite', index)
        with closing(sqlite3.connect(index)) as db, db:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
                          VALUES(?,?,?,?,?,0,1)''', ('browser-user', 'browser-user', 'browser@outside.invalid',
                          hash_password('synthetic-password-123', 'browser-user'), 'Synthetic Browser'))
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
            'PROBLEM_RESEARCH_ACCESS': 'campus', 'PROBLEM_RESEARCH_ROLE_GUARD': '1',
            'PUBLIC_ORIGIN': f'https://localhost:{port}', 'SESSION_SECRET': 'synthetic-browser-secret-' * 3,
            'PROBLEM_TRIAL_MANIFEST': str(manifest), 'PROBLEM_EDITORIAL_DB': str(build / 'editorial.sqlite'),
            'PROBLEM_BODY_AUDIT_DB': str(build / 'audit.sqlite')})
        for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB',
                     'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'):
            os.environ.pop(name, None)
        from site_app.internal_archive import app
        import uvicorn

        async def synthetic_proxy(scope, receive, send):
            if scope['type'] == 'http':
                scope = dict(scope)
                scope['scheme'] = 'https'
            await app(scope, receive, send)

        print(f'SYNTHETIC LOOPBACK ONLY: http://localhost:{port}/login', flush=True)
        try:
            uvicorn.Server(uvicorn.Config(synthetic_proxy, log_level='warning', ws='none')).run(sockets=[listener])
        finally:
            listener.close()


if __name__ == '__main__':
    main()
