"""Upgrade only a new copy of the L184 synthetic old-version database."""
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from site_app.avatar import prepare_avatar
from site_app.db import init_db

web = Path(__file__).resolve().parents[3]
record = json.loads((web / 'docs/worklog/l184/rollback-readiness-isolation.json').read_text(encoding='utf-8-sig'))
source = Path(record['folder']).resolve()
temp = Path(tempfile.gettempdir()).resolve()
if source.parent != temp or not source.name.startswith('community-l184-rollback-isolation-'):
    raise SystemExit('Unexpected rehearsal path')
root = Path(tempfile.mkdtemp(prefix='community-l184-avatar-legacy-'))
target = root / 'legacy-copy.sqlite'
with sqlite3.connect((source / 'before.sqlite').as_uri() + '?mode=ro', uri=True) as old, sqlite3.connect(target) as new:
    old.backup(new)


def inventory():
    with sqlite3.connect(target.as_uri() + '?mode=ro', uri=True) as db:
        counts = {name: db.execute('SELECT count(*) FROM ' + name).fetchone()[0] for name in ('users', 'posts', 'attachments')}
        files = [(row[0], hashlib.sha256(row[1]).hexdigest()) for row in db.execute('SELECT id,content FROM attachments ORDER BY id')]
        return counts, files


before = inventory()
with ThreadPoolExecutor(max_workers=2) as pool:
    list(pool.map(lambda _: init_db(target), range(2)))
init_db(target)
after = inventory()
with sqlite3.connect(target.as_uri() + '?mode=ro', uri=True) as db:
    integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
    foreign = db.execute('PRAGMA foreign_key_check').fetchall()
    avatars = db.execute('SELECT count(*) FROM user_avatars').fetchone()[0]
assert before == after and integrity == 'ok' and not foreign and avatars == 0
sample = io.BytesIO()
Image.new('RGB', (160, 160), 'blue').save(sample, 'PNG')
content = prepare_avatar(sample.getvalue(), 500, 500, 100)
with sqlite3.connect(target) as db:
    db.execute('INSERT INTO user_avatars(user_id,content,version) VALUES (?,?,?)', ('user-b', content, 1))
old_web = web.parent / 'community-local-baseline/community-web'
revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=old_web.parent, text=True).strip()
if revision != '7db30a2c172f414d4fcb95c7d9b2a6fa90bf2709':
    raise SystemExit('Unexpected old revision')
env = dict(os.environ)
env.pop('PYTHONPATH', None)
env.update(COMMUNITY_DB=str(target), SITE_ENV='test', DEMO_FIXTURES='0', PYTHONDONTWRITEBYTECODE='1',
           PYTHONUTF8='1', SESSION_SECRET='avatar-legacy-synthetic', PUBLIC_ORIGIN='http://testserver')
probe = '''
import json
from fastapi.testclient import TestClient
from site_app.main import create_app
with TestClient(create_app()) as client:
    profile = client.get('/api/v1/users/qiao-bei')
    image = client.get('/users/qiao-bei/avatar.png')
    print(json.dumps({'profileStatus': profile.status_code, 'newImageStatus': image.status_code}))
'''
old_result = subprocess.run([sys.executable, '-c', probe], cwd=old_web, env=env, check=True,
                            capture_output=True, text=True, encoding='utf-8', timeout=60)
old_result = json.loads(old_result.stdout)
with sqlite3.connect(target.as_uri() + '?mode=ro', uri=True) as db:
    after_old = db.execute("SELECT content,version FROM user_avatars WHERE user_id='user-b'").fetchone()
assert old_result == {'profileStatus': 200, 'newImageStatus': 404} and after_old == (content, 1)
init_db(target)
with sqlite3.connect(target.as_uri() + '?mode=ro', uri=True) as db:
    after_current = db.execute("SELECT content,version FROM user_avatars WHERE user_id='user-b'").fetchone()
assert after_current == (content, 1)
print(json.dumps({'root': str(root), 'counts': before[0], 'files': len(before[1]), 'unchanged': before == after,
                  'integrity': integrity, 'foreignKeyErrors': len(foreign), 'avatars': avatars, 'concurrentUpgrades': 2,
                  'oldProfileStatus': old_result['profileStatus'], 'oldImageStatus': old_result['newImageStatus'],
                  'avatarRetainedAfterOldCode': after_current == (content, 1), 'oldRevision': revision}))
