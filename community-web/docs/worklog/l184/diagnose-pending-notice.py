"""Reproduce the existing pending-quote notification on an isolated fixture only."""
import os
import sqlite3
import sys
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-pending-notice-v1.sqlite'
if not path.is_file():
    raise SystemExit('Create the isolated fixture with make-long-thread.py first.')
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='0',
                  SESSION_SECRET='l184-pending-notice-isolated-secret', PUBLIC_ORIGIN='http://127.0.0.1:8000')
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from fastapi.testclient import TestClient
from site_app.main import create_app

with sqlite3.connect(path) as db:
    db.execute("UPDATE communities SET reply_premod=1 WHERE id='nt'")
    before = db.execute("SELECT count(*) FROM notifications WHERE user_id='user-a'").fetchone()[0]
with TestClient(create_app()) as client:
    login = client.post('/api/v1/auth/login', json={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}).json()
    reply = client.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + login['token']},
                        json={'sourceMarkdown': '待审通知隔离样例', 'quoteRef': {'topicId': 102, 'postNumber': 3},
                              'intentId': 'l184-pending-notice-v1'})
    reply.raise_for_status()
    state = reply.json()['state']
with sqlite3.connect(path) as db:
    after = db.execute("SELECT count(*) FROM notifications WHERE user_id='user-a'").fetchone()[0]
print(f'isolated reproduction: reply_state={state}, new_recipient_notifications={after-before}')
