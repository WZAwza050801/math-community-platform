"""Open a new copy of the restored four databases through the application."""
import json
import os
from pathlib import Path
import shutil
import sqlite3

root = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo'
restored = root / 'demo-restore-v1'
probe = root / 'demo-restore-probe-v1'
probe.mkdir(exist_ok=False)
for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
    shutil.copy2(restored / name, probe / name)
private = json.loads((root / 'active/local-credentials.json').read_text(encoding='utf-8'))
os.environ.update(SITE_ENV='staging', DEMO_FIXTURES='0', PROBLEM_RESEARCH_ACCESS='campus',
                  COMMUNITY_DB=str(probe / 'site.sqlite'), PROBLEM_EDITORIAL_DB=str(probe / 'editorial.sqlite'),
                  PROBLEM_METADATA_DB=str(probe / 'metadata.sqlite'), PROBLEM_REVIEW_DB=str(probe / 'reviews.sqlite'),
                  PUBLIC_ORIGIN='https://testserver', SESSION_SECRET=private['session_secret'])
for key in ('PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB'):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient
from site_app.internal_archive import app

with TestClient(app, base_url='https://testserver') as client:
    login = client.post('/api/v1/auth/login', json={'email': 'demo-reviewer@example.invalid',
                                                     'password': private['password']})
    assert login.status_code == 200
    problem = client.get('/problems/op-2026-001622')
    review = client.get('/internal/editorial/op-2026-001622')
    topic = client.get('/discussions/2')
    assert problem.status_code == review.status_code == topic.status_code == 200
    assert '/discussions/2' in problem.text
    assert '自动演示记录：此意见只验证版本绑定流程' in review.text
    assert '演示子问题' in topic.text
with sqlite3.connect(probe / 'site.sqlite') as db:
    counts = {'problems': db.execute('SELECT count(*) FROM problems').fetchone()[0],
              'cards': db.execute('SELECT count(*) FROM research_cards').fetchone()[0],
              'unlinked_cards': db.execute('SELECT count(*) FROM research_cards WHERE canonical_uid IS NULL').fetchone()[0]}
assert counts == {'problems': 12786, 'cards': 16250, 'unlinked_cards': 2462}
print(json.dumps({'counts': counts, 'problem': problem.status_code, 'review': review.status_code,
                  'discussion': topic.status_code, 'linked_topic_and_note': True}, ensure_ascii=False))
