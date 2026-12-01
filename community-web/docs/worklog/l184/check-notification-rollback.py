"""Run the older local snapshot against an isolated SQLite backup; never modify the source fixture."""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

temp = Path(os.environ['TEMP'])
source = temp / 'community-l184-notifications-v2.sqlite'
destination = temp / 'community-l184-notifications-rollback-v1.sqlite'
baseline = Path(__file__).resolve().parents[4] / 'community-local-baseline' / 'community-web'
if not source.is_file() or not (baseline / 'site_app' / 'main.py').is_file():
    raise SystemExit('The L184 synthetic source and local baseline checkout must both exist.')
fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
os.close(fd)
with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
    src.backup(dst)
env = os.environ.copy()
env.update(SITE_ENV='test', COMMUNITY_DB=str(destination), DEMO_FIXTURES='0',
           SESSION_SECRET='l184-notification-rollback-test-secret', PUBLIC_ORIGIN='http://127.0.0.1:8000')
code = '''
from fastapi.testclient import TestClient
from site_app.main import create_app
from site_app.db import connect
from site_app.writes import _notify
with TestClient(create_app()) as client:
    result = client.post('/api/v1/auth/login', json={'email':'lin.an@campus.example','password':'fixture-password'})
    result.raise_for_status()
    notices = client.get('/api/v1/me/notifications').json()['items']
    print('old_reader_succeeded=', isinstance(notices, list))
    print('old_reader_exposes_pending_legacy=', any(n['id']=='legacy-pending-fixture' for n in notices))
    with connect(client.app.state.settings.db_path) as db:
        _notify(db, 'user-a', '旧版合成通知', None, None)
        print('old_writer_default_kind=', db.execute("SELECT kind FROM notifications WHERE body=?", ('旧版合成通知',)).fetchone()['kind'])
'''
result = subprocess.run([sys.executable, '-c', code], cwd=baseline, env=env, text=True, capture_output=True, check=True)
print(result.stdout.strip())
print(f'isolated_backup={destination}')
