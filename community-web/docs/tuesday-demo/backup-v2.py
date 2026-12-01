"""Back up and verify the stopped, dedicated demo without overwriting older copies."""
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3

root = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo'
active = root / 'active'
backup_dir, restored, probe = [root / name for name in
    ('demo-backup-v2', 'demo-restore-v2', 'demo-restore-probe-v2')]
if any(path.exists() for path in (backup_dir, restored, probe)):
    raise SystemExit('A v2 destination already exists; nothing was overwritten')
with socket.socket() as sock:
    if sock.connect_ex(('127.0.0.1', 18965)) == 0:
        raise SystemExit('Stop the dedicated demo service before making the four-database backup')

from site_app.research_backup_l188 import backup, verify

names = ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite')
manifest = backup(*(active / name for name in names), backup_dir)
verify(backup_dir)
shutil.copytree(backup_dir, restored)
verify(restored)
shutil.copytree(restored, probe)
private = json.loads((active / 'local-credentials.json').read_text(encoding='utf-8'))
os.environ.update(SITE_ENV='staging', DEMO_FIXTURES='0', PROBLEM_RESEARCH_ACCESS='campus',
                  COMMUNITY_DB=str(probe / 'site.sqlite'), PROBLEM_EDITORIAL_DB=str(probe / 'editorial.sqlite'),
                  PROBLEM_METADATA_DB=str(probe / 'metadata.sqlite'), PROBLEM_REVIEW_DB=str(probe / 'reviews.sqlite'),
                  PUBLIC_ORIGIN='https://testserver', SESSION_SECRET=private['session_secret'])
for key in ('PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB', 'PILOT_SMTP_HOST', 'PILOT_SMTP_FROM',
            'PILOT_SMTP_AUTHORIZATION', 'PILOT_EMAIL_DOMAINS'):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient
from site_app.internal_archive import app

with TestClient(app, base_url='https://testserver') as client:
    login = client.post('/api/v1/auth/login', json={'email': 'demo-reviewer@example.invalid',
                                                     'password': private['password']})
    assert login.status_code == 200
    problem = client.get('/problems/op-2026-001622')
    review = client.get('/internal/editorial/op-2026-001622')
    topic = client.get('/api/v1/discussions/2')
    assert problem.status_code == review.status_code == topic.status_code == 200
    assert '/discussions/2' in problem.text
    assert '自动演示记录：此意见只验证版本绑定流程' in review.text
    posts = {post['postNumber']: post for post in topic.json()['posts']}
    assert all(posts[number]['quoteRef']['postNumber'] == 1 for number in (3, 4))
with sqlite3.connect((restored / 'site.sqlite').resolve().as_uri() + '?mode=ro', uri=True) as db:
    unlinked = db.execute('SELECT count(*) FROM research_cards WHERE canonical_uid IS NULL').fetchone()[0]
assert unlinked == 2462
print(json.dumps({'counts': manifest['counts'], 'backup_and_restore_verified': True,
                  'problem_review_and_topic': True, 'quoted_reply_floors': [3, 4],
                  'unlinked_cards': unlinked,
                  'cross_database_atomic': manifest['cross_database_atomic']}))
