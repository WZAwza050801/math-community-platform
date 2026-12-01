"""Rehearse rollback only on new temp databases; never touches a live database or checkout."""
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
old_cwd = baseline / 'community-web'
revision = subprocess.check_output(['git', '-C', str(baseline), 'rev-parse', 'HEAD'], text=True).strip()
assert revision == '7db30a2c172f414d4fcb95c7d9b2a6fa90bf2709'
folder = Path(tempfile.mkdtemp(prefix='community-l184-rollback-isolation-'))
before, upgraded, retained, restored = [folder / name for name in
                                         ('before.sqlite', 'upgraded.sqlite', 'retained.sqlite', 'restored.sqlite')]
env = os.environ.copy()
env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8', SITE_ENV='test',
           DEMO_FIXTURES='0', SESSION_SECRET='isolated-rollback-only', PUBLIC_ORIGIN='http://testserver')


def old_child(code, *args):
    output = subprocess.run([sys.executable, '-c', code, *map(str, args)], cwd=old_cwd, env=env,
                            check=True, capture_output=True, encoding='utf-8')
    return json.loads(output.stdout)


old_child('''
import json,sys
from pathlib import Path
from site_app.db import init_db,connect,seed_demo
p=Path(sys.argv[1]); init_db(p)
with connect(p) as conn: seed_demo(conn)
print(json.dumps({'created':True}))
''', before)


def backup(source, destination):
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as old, sqlite3.connect(destination) as new:
        old.backup(new)


backup(before, upgraded)
sys.path.insert(0, str(root))
from fastapi.testclient import TestClient
from site_app.main import create_app
os.environ.update(env, COMMUNITY_DB=str(upgraded))
secret, content = 'ROLLBACK-PRIVATE-SYNTHETIC', b'private synthetic tex file'
with TestClient(create_app()) as client:
    login = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    assert login.status_code == 200
    client.cookies.clear()
    auth = {'Authorization': 'Bearer ' + login.json()['token']}
    stage = client.post('/api/v1/me/file-drafts/rollback-isolation-file', params={'name': 'private.tex'},
                        headers={**auth, 'Content-Type': 'application/octet-stream'}, content=content)
    assert stage.status_code == 200, stage.text
    attachment = stage.json()['attachmentId']
    post = client.post('/api/v1/discussions/102/replies', headers=auth,
                       json={'sourceMarkdown': '公开 [replyview]' + secret + '[/replyview]',
                             'intentId': 'rollback-isolation-reply', 'attachmentIds': [attachment]})
    assert post.status_code == 200, post.text
    number = post.json()['postNumber']
    page = client.get(f'/api/v1/discussions/102?postNumber={number}')
    assert secret not in page.text
    assert client.get('/api/v1/attachments/' + attachment + '/content').status_code == 404
    assert client.get('/api/v1/attachments/' + attachment + '/content', headers=auth).content == content
    quote = client.post('/api/v1/discussions/102/replies', headers=auth,
                        json={'sourceMarkdown': '合成引用回复', 'intentId': 'rollback-isolation-quote',
                              'quoteRef': {'topicId': 102, 'postNumber': number, 'excerpt': secret}})
    assert quote.status_code == 200, quote.text
    quote_number = quote.json()['postNumber']
    guest_quote = client.get(f'/api/v1/discussions/102?postNumber={quote_number}').json()
    assert next(item for item in guest_quote['posts'] if item['postNumber'] == quote_number)['quoteRef']['excerpt'] is None
    assert secret not in client.get(f'/discussions/102?postNumber={quote_number}').text

backup(upgraded, retained)
backup(before, restored)
with sqlite3.connect(retained.as_uri() + '?mode=ro', uri=True) as conn:
    assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    saved = conn.execute('SELECT source_markdown FROM posts WHERE topic_id=102 AND post_number=?', (number,)).fetchone()[0]
    file = conn.execute('SELECT content FROM attachments WHERE id=?', (attachment,)).fetchone()[0]
    saved_quote = conn.execute('SELECT quote_excerpt FROM posts WHERE topic_id=102 AND post_number=?', (quote_number,)).fetchone()[0]
    assert secret in saved and hashlib.sha256(file).digest() == hashlib.sha256(content).digest()
    assert saved_quote == secret
with sqlite3.connect(restored.as_uri() + '?mode=ro', uri=True) as conn:
    assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert conn.execute('SELECT 1 FROM posts WHERE topic_id=102 AND post_number=?', (number,)).fetchone() is None

probe = '''
import json,os,sys
from fastapi.testclient import TestClient
os.environ['COMMUNITY_DB']=sys.argv[1]
from site_app.main import create_app
with TestClient(create_app()) as client:
 page=client.get('/api/v1/discussions/102?postNumber='+sys.argv[2])
 file=client.get('/api/v1/attachments/'+sys.argv[3]+'/content')
 html=client.get('/discussions/102?postNumber='+sys.argv[4])
 quoted=next((p for p in page.json()['posts'] if p['postNumber']==int(sys.argv[4])),None)
 print(json.dumps({'status':page.status_code,'secretVisible':'ROLLBACK-PRIVATE-SYNTHETIC' in page.text,
                   'attachmentStatus':file.status_code,'targetState':page.json().get('targetState'),
                   'htmlSecretVisible':'ROLLBACK-PRIVATE-SYNTHETIC' in html.text,
                   'quoteSecretVisible':bool(quoted and quoted.get('quoteRef') and quoted['quoteRef'].get('excerpt')=='ROLLBACK-PRIVATE-SYNTHETIC')}))
'''
unsafe = old_child(probe, upgraded, number, attachment, quote_number)
isolated = old_child(probe, restored, number, attachment, quote_number)
assert unsafe['secretVisible'] and unsafe['htmlSecretVisible'] and unsafe['quoteSecretVisible'] and unsafe['attachmentStatus'] == 200
assert not isolated['secretVisible'] and not isolated['htmlSecretVisible'] and not isolated['quoteSecretVisible'] and isolated['attachmentStatus'] == 404
assert isolated['targetState'] == 'missing'
print(json.dumps({'folder': str(folder), 'unsafeSameDatabase': unsafe, 'oldSnapshot': isolated,
                  'newWritePreservedOnlyInOfflineBackup': True, 'newPostNumber': number,
                  'fileHash': hashlib.sha256(content).hexdigest(), 'automaticReconciliation': False}))
