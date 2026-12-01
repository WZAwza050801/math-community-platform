"""Check the opt-in role boundary on a new local copy of the verified v53 restore.

The original bundle is opened read-only. Only synthetic accounts and sessions are
added to the new copy; no secret or research text is printed or saved in results.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
from site_app.research_backup_l188 import verify


def main():
    source = (Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo/demo-restore-v2').resolve(strict=True)
    target = Path(r'D:\数学研究平台开发\_scratch\l184-role-v53-v1').resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('Source and target must be separate')
    verify(source)
    target.mkdir(exist_ok=False)
    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        with closing(sqlite3.connect((source / name).as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(target / name)) as replica:
                original.backup(replica)

    index = target / 'site.sqlite'
    with sqlite3.connect(index) as db:
        for identity, roles in [('role-test-member', []), ('role-test-reviewer', ['archive_editor'])]:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                          campus_eligible,email_verified,roles) VALUES(?,?,?,?,?,1,1,?)''',
                       (identity, identity, identity + '@example.invalid', 'not-a-password', identity, json.dumps(roles)))
            db.execute('INSERT INTO sessions VALUES(?,?,?,?,?)',
                       (identity + '-session', identity, 1, identity + '-csrf', '2999-01-01T00:00:00Z'))

    os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'PROBLEM_RESEARCH_ACCESS': 'campus',
                       'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'COMMUNITY_DB': str(index),
                       'PROBLEM_EDITORIAL_DB': str(target / 'editorial.sqlite'),
                       'PROBLEM_METADATA_DB': str(target / 'metadata.sqlite'),
                       'PROBLEM_REVIEW_DB': str(target / 'reviews.sqlite'),
                       'SESSION_SECRET': 'isolated-v53-role-test-secret-only-00000000000000',
                       'PUBLIC_ORIGIN': 'https://campus.example.edu'})
    for key in ('PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB', 'PILOT_SMTP_HOST', 'PILOT_SMTP_FROM',
                'PILOT_SMTP_AUTHORIZATION', 'PILOT_EMAIL_DOMAINS'):
        os.environ.pop(key, None)
    from site_app.internal_archive import app

    uid = 'op-2026-001622'
    checks = {}
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'role-test-reviewer-session')
        card = client.get('/api/v1/problems/' + uid)
        assert card.status_code == 200 and card.json()['statement']
        sources = card.json().get('sources', [])
        assert sources
        source_id = sources[0]['id']
        assert client.get('/internal/editorial/' + uid).status_code == 200
        assert client.get('/api/v1/search', params={'q': uid, 'scope': 'problem'}).json()['items']
        checks['reviewer_can_read_candidate_and_draft'] = True
        client.cookies.set('session', 'role-test-member-session')
        for path in ('/api/v1/problems/' + uid, '/problems/' + uid, '/api/v1/sources/' + source_id,
                     '/sources/' + source_id, '/internal/editorial/' + uid):
            result = client.get(path)
            assert result.status_code == 404 and 'no-store' in result.headers.get('cache-control', '')
        assert client.get('/api/v1/problems').json()['items'] == []
        assert client.get('/api/v1/search', params={'q': uid, 'scope': 'problem'}).json()['items'] == []
        hidden = client.post('/staff/problems/' + uid + '/events', data={'kind': 'invalid'})
        missing = client.post('/staff/problems/no-such-problem/events', data={'kind': 'invalid'})
        assert hidden.status_code == missing.status_code == 404 and hidden.text == missing.text
        checks['member_cannot_read_or_probe_candidate'] = True
        assert client.get('/api/v1/discussions/2').status_code == 200
        checks['member_can_read_community_discussion'] = True
        client.cookies.set('session', 'role-test-reviewer-session')
        with sqlite3.connect(index) as db:
            db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='role-test-reviewer'")
        assert client.get('/api/v1/problems/' + uid).status_code == 404
        assert client.get('/internal/editorial/' + uid).status_code == 404
        checks['revocation_applies_to_new_requests'] = True
    print(json.dumps({'fixture': 'verified-v53-restore-v2-copy', 'checks': checks}, ensure_ascii=False))


if __name__ == '__main__':
    main()
