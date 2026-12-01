"""Exercise governance on new temporary copies of the restored demonstration databases."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing

root = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo'
source = root / 'demo-restore-v1'
private = json.loads((root / 'active/local-credentials.json').read_text(encoding='utf-8'))
temporary = tempfile.TemporaryDirectory(prefix='community-governance-check-')
temp = Path(temporary.name).resolve(strict=True)
temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
if temp.parent != temp_root or not temp.name.startswith('community-governance-check-') or temp.is_symlink():
    raise RuntimeError('Unexpected temporary governance directory')
for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
    with closing(sqlite3.connect((source / name).resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as src:
        with closing(sqlite3.connect(temp / name)) as dst:
            src.backup(dst)

os.environ.update(SITE_ENV='staging', DEMO_FIXTURES='0', PROBLEM_RESEARCH_ACCESS='campus',
                  COMMUNITY_DB=str(temp / 'site.sqlite'), PROBLEM_EDITORIAL_DB=str(temp / 'editorial.sqlite'),
                  PROBLEM_METADATA_DB=str(temp / 'metadata.sqlite'), PROBLEM_REVIEW_DB=str(temp / 'reviews.sqlite'),
                  PUBLIC_ORIGIN='https://testserver', SESSION_SECRET=private['session_secret'])
for key in ('PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB'):
    os.environ.pop(key, None)

with closing(sqlite3.connect(temp / 'site.sqlite')) as db, db:
    password_hash = db.execute("SELECT password_hash FROM users WHERE forum_user_id='demo-staff'").fetchone()[0]
    db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                  campus_eligible,email_verified,roles) VALUES(?,?,?,?,?,1,1,?)''',
               ('demo-second-staff', 'demo-second-staff', 'demo-second-staff@example.invalid',
                password_hash, '合成复核站务', '["staff"]'))
    assert db.execute('SELECT author_id,state FROM posts WHERE topic_id=2 AND post_number=1').fetchone() == ('demo-reviewer', 'published')

from fastapi.testclient import TestClient
from site_app.internal_archive import app

with TestClient(app, base_url='https://testserver') as client:
    def auth(account):
        response = client.post('/api/v1/auth/login', json={'email': account + '@example.invalid',
                                                            'password': private['password']})
        assert response.status_code == 200
        return {'Authorization': 'Bearer ' + response.json()['token']}

    reporter, subject, first, second = [auth(name) for name in
        ('demo-reader', 'demo-reviewer', 'demo-staff', 'demo-second-staff')]
    report = client.post('/api/v1/reports', headers=reporter, json={'topicId': 2, 'postNumber': 1,
        'ruleCode': 'abuse', 'note': '隔离副本合成举报', 'intentId': 'demo-governance-report-01'})
    assert report.status_code == 200, report.text
    decision = client.post('/api/v1/staff/decisions', headers=first, json={'reportId': report.json()['reportId'],
        'action': 'uphold', 'pointsDelta': -3, 'reason': '隔离副本合成处理', 'expectedVersion': 1,
        'restrictionKind': 'posting', 'intentId': 'demo-governance-decision-01'})
    assert decision.status_code == 200, decision.text
    before = client.get('/api/v1/me/reputation', headers=subject).json()
    assert next(x for x in before['entries'] if x['decisionId'] == decision.json()['decisionId'])['restrictionActive']
    appeal = client.post('/api/v1/me/appeals', headers=subject,
                         json={'decisionId': decision.json()['decisionId'], 'reason': '隔离副本请求复核'})
    assert appeal.status_code == 200, appeal.text
    url = f"/api/v1/staff/appeals/{appeal.json()['appealId']}/decisions"
    payload = {'outcome': 'reverse', 'reason': '隔离副本独立复核', 'expectedVersion': 1,
               'intentId': 'demo-governance-review-01'}
    assert client.post(url, headers=first, json=payload).status_code == 403
    with closing(sqlite3.connect(temp / 'site.sqlite')) as db, db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='demo-second-staff'")
    assert client.post(url, headers=second, json=payload).status_code == 403
    with closing(sqlite3.connect(temp / 'site.sqlite')) as db, db:
        db.execute("UPDATE users SET roles='[\"staff\"]' WHERE forum_user_id='demo-second-staff'")
    reviewed = client.post(url, headers=second, json=payload)
    assert reviewed.status_code == 200, reviewed.text
    assert client.post(url, headers=second, json=payload).json() == reviewed.json()
    reputation = client.get('/api/v1/me/reputation', headers=subject)
    assert reputation.status_code == 200 and reputation.headers['cache-control'] == 'private, no-store'
    item = next(x for x in reputation.json()['entries'] if x['decisionId'] == decision.json()['decisionId'])
    assert item['appealState'] == 'reversed' and item['effectivePointsDelta'] == 0 and not item['restrictionActive']
    assert '隔离副本独立复核' not in client.get('/api/v1/users/demo-reviewer', headers=reporter).text
    result = {'topic': 2, 'report': 'created', 'original_staff_self_review': 403,
              'revoked_staff_review': 403, 'independent_review': 'reversed',
              'restriction_removed': True, 'subject_sees_result': True,
              'public_reason_hidden': True, 'retry_idempotent': True}
if temp.is_symlink() or temp.resolve(strict=True).parent != temp_root:
    raise RuntimeError('Temporary governance directory changed before cleanup')
temporary.cleanup()
assert not temp.exists()
result['temporary_copy_removed'] = True
print(json.dumps(result))
