"""Reproduce the old-code upgrade and unsafe rollback on disposable databases only."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[3]
baseline = root.parent / 'community-local-baseline'
expected = '7db30a2c172f414d4fcb95c7d9b2a6fa90bf2709'
revision = subprocess.check_output(['git', '-C', str(baseline), 'rev-parse', 'HEAD'], text=True).strip()
if revision != expected:
    raise SystemExit('The read-only baseline revision does not match this audit.')
folder = Path(tempfile.mkdtemp(prefix='community-l184-attachment-audit-'))
old, upgraded, rollback = (folder / name for name in ('old.sqlite', 'upgraded.sqlite', 'rollback.sqlite'))
env = os.environ.copy()
env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', SITE_ENV='test', DEMO_FIXTURES='1',
           SESSION_SECRET='isolated-attachment-audit', PUBLIC_ORIGIN='http://testserver')
old_cwd = baseline / 'community-web'


def child(script, *args):
    result = subprocess.run([sys.executable, '-c', script, *map(str, args)], cwd=old_cwd, env=env,
                            check=True, capture_output=True, encoding='utf-8')
    return json.loads(result.stdout)


old_result = child(r'''
import hashlib,json,sys
from pathlib import Path
from site_app.db import init_db,connect,seed_demo
p=Path(sys.argv[1]); init_db(p)
with connect(p) as c:
 seed_demo(c)
 c.execute("INSERT INTO attachment_uploads (id,actor_id,intent_id,body_hash,content,created_at,expires_at) VALUES ('img-12345678901234567890123456789012','user-a','real-old-draft-1','digest',x'010203','2026','9999')")
 rows=[(r['id'],r['name'],r['media_type'],hashlib.sha256(r['content']).hexdigest()) for r in c.execute('SELECT id,name,media_type,content FROM attachments ORDER BY id')]
print(json.dumps({'source':__import__('site_app.db',fromlist=['x']).__file__,'files':rows}))
''', old)
if not Path(old_result['source']).resolve().is_relative_to(old_cwd.resolve()):
    raise SystemExit('Old database was not created by the baseline checkout.')


def backup(source, destination):
    with sqlite3.connect('file:' + source.as_posix() + '?mode=ro', uri=True) as a, sqlite3.connect(destination) as b:
        a.backup(b)


backup(old, upgraded)
sys.path.insert(0, str(root))
from site_app.db import connect, init_db  # noqa: E402
from site_app.main import create_app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

init_db(upgraded)
init_db(upgraded)
with connect(upgraded) as c:
    files = [(r['id'], r['name'], r['media_type'], hashlib.sha256(r['content']).hexdigest())
             for r in c.execute('SELECT id,name,media_type,content FROM attachments ORDER BY id')]
    assert [list(item) for item in files] == old_result['files']
    draft = c.execute("SELECT content,media_type FROM attachment_uploads WHERE intent_id='real-old-draft-1'").fetchone()
    assert bytes(draft['content']) == b'\x01\x02\x03' and draft['media_type'] == 'image/png'
    assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not c.execute('PRAGMA foreign_key_check').fetchall()

os.environ.update(env, COMMUNITY_DB=str(upgraded))
with TestClient(create_app()) as c:
    token = c.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()['token']
    c.cookies.clear()
    headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/octet-stream'}

    def publish(intent, name, data, body):
        staged = c.post('/api/v1/me/file-drafts/' + intent, params={'name': name}, headers=headers, content=data)
        assert staged.status_code == 200, staged.text
        attachment = staged.json()['attachmentId']
        posted = c.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + token},
                        json={'sourceMarkdown': body, 'intentId': intent + '-post', 'attachmentIds': [attachment]})
        assert posted.status_code == 200, posted.text
        return attachment

    data = b'a' * (20 * 1024 * 1024)
    large = publish('upgrade-boundary-file', 'boundary.txt', data, '隔离升级附件')
    response = c.get('/api/v1/attachments/' + large + '/content')
    assert response.status_code == 200 and hashlib.sha256(response.content).digest() == hashlib.sha256(data).digest()
    assert response.headers['content-disposition'].startswith('attachment')
    restricted = publish('upgrade-restricted-file', 'restricted.tex', b'PRIVATE-UPGRADE-FIXTURE',
                         '公开 [replyview]合成秘密[/replyview]')
    assert c.get('/api/v1/attachments/' + restricted + '/content').status_code == 404
    assert c.get('/api/v1/attachments/' + restricted + '/content', headers={'Authorization': 'Bearer ' + token}).status_code == 200

backup(upgraded, rollback)
env['COMMUNITY_DB'] = str(rollback)
old_read = child(r'''
import json,sys
from fastapi.testclient import TestClient
from site_app.main import create_app
with TestClient(create_app()) as c:
 rows={name:c.get('/api/v1/attachments/'+id+'/content').status_code for name,id in [('old_png','demo-image-1'),('old_pdf','demo-pdf-1'),('new_restricted',sys.argv[1])]}
 print(json.dumps(rows))
''', restricted)
assert old_read == {'old_png': 200, 'old_pdf': 200, 'new_restricted': 200}
print(json.dumps({'baseline': revision, 'directory': str(folder), 'old_files': len(files), 'draft_preserved': True,
                  'large_bytes': len(data), 'current_restricted_guest': 404,
                  'old_rollback_restricted_guest': old_read['new_restricted'], 'rollback_safe': False}, ensure_ascii=False, indent=2))
