"""Test the campus member boundary on a temporary copy of a curated archive."""
from __future__ import annotations

import argparse
from contextlib import closing
import html
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build_dir', type=Path)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    build_dir, manifest = args.build_dir.resolve(strict=True), args.manifest.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='campus-staging-smoke-') as temporary:
        index = Path(temporary) / 'index.sqlite'
        shutil.copy2(build_dir / 'index.sqlite', index)
        with closing(sqlite3.connect(index)) as db, db:
            uid = db.execute('SELECT problem_uid FROM problems ORDER BY problem_uid LIMIT 1').fetchone()[0]
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
                          VALUES('smoke-user','smoke-user','smoke@example.invalid','x','Synthetic User',0,1)""")
            db.execute("INSERT INTO sessions VALUES('smoke-session','smoke-user',1,'smoke-csrf','2999-01-01T00:00:00Z')")
        os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
            'PROBLEM_RESEARCH_ACCESS': 'campus', 'PROBLEM_RESEARCH_ROLE_GUARD': '1',
            'PUBLIC_ORIGIN': 'https://campus.example.invalid', 'SESSION_SECRET': 'synthetic-test-secret-' * 3,
            'PROBLEM_TRIAL_MANIFEST': str(manifest), 'PROBLEM_EDITORIAL_DB': str(build_dir / 'editorial.sqlite'),
            'PROBLEM_BODY_AUDIT_DB': str(build_dir / 'audit.sqlite')})
        for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB',
                     'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'):
            os.environ.pop(name, None)
        from fastapi.testclient import TestClient
        from site_app.internal_archive import app
        with closing(sqlite3.connect(build_dir / 'editorial.sqlite')) as db:
            title = db.execute('SELECT title FROM editorial WHERE uid=?', (uid,)).fetchone()[0]
        with TestClient(app, base_url='https://campus.example.invalid') as client:
            assert client.get('/api/v1/problems/' + uid).status_code == 401
            client.cookies.set('session', 'smoke-session')
            assert client.get('/api/v1/campus-trial-access').status_code == 204
            listing = client.get('/problems')
            assert listing.status_code == 200 and 'data-trial-member="1"' in listing.text
            assert '/internal/editorial' not in listing.text
            problem = client.get('/problems/' + uid)
            assert problem.status_code == 200 and title in html.unescape(problem.text)
            assert 'data-trial-member="1"' in problem.text and '/internal/editorial/' not in problem.text
            assert client.get('/internal/editorial').status_code == 404
            compose = client.get(f'/internal/problems/{uid}/discuss')
            assert compose.status_code == 200
            intent = re.search(r'name="intentId" value="([^"]+)"', compose.text).group(1)
            response = client.post('/communities/research-problems/compose', follow_redirects=False,
                data={'writeCsrf': 'smoke-csrf', 'intentId': intent, 'problemUid': uid,
                      'topicKind': 'discussion', 'title': '合成测试讨论', 'sourceMarkdown': r'讨论公式 \(x^2\)。'})
            assert response.status_code == 303, (response.status_code, response.text[:500])
            with closing(sqlite3.connect(index)) as db:
                topic = db.execute('SELECT topic_id FROM topic_problems WHERE problem_uid=?', (uid,)).fetchone()[0]
            reply = client.get(f'/discussions/{topic}/reply', params={'postNumber': 1})
            intent = re.search(r'name="intentId" value="([^"]+)"', reply.text).group(1)
            response = client.post(f'/discussions/{topic}/reply', follow_redirects=False,
                data={'writeCsrf': 'smoke-csrf', 'intentId': intent, 'postNumber': '1',
                      'excerpt': r'\(x^2\)', 'sourceMarkdown': r'回复公式 \(y^2\)。'})
            assert response.status_code == 303
            with closing(sqlite3.connect(index)) as db:
                assert r'\(y^2\)' in db.execute('SELECT source_markdown FROM posts WHERE topic_id=? AND post_number=2', (topic,)).fetchone()[0]
            client.cookies.clear()
            assert client.get(f'/api/v1/discussions/{topic}').status_code == 401
            assert client.get(f'/discussions/{topic}', follow_redirects=False).status_code == 303
        print(json.dumps({'scope': 'synthetic_https_testclient', 'sample_uid': uid, 'candidate_count': len(app.state.campus_trial_uids),
                          'member_read_discuss_reply': True, 'anonymous_denied': True, 'editorial_denied': True}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
