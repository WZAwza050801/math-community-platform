"""Exercise a locally built archive with a disposable synthetic account and database."""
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


def smoke(build_dir: Path):
    receipt = json.loads((build_dir / 'build-receipt.json').read_text(encoding='utf-8'))
    if receipt.get('scope') != 'loopback_only':
        raise ValueError('requires a local-only build')
    with tempfile.TemporaryDirectory(prefix='campus-trial-smoke-') as tmp:
        index = Path(tmp) / 'index.sqlite'
        shutil.copy2(build_dir / 'index.sqlite', index)
        with closing(sqlite3.connect(index)) as db, db:
            uid = db.execute('SELECT problem_uid FROM problems ORDER BY problem_uid LIMIT 1').fetchone()[0]
            assert db.execute('SELECT count(*) FROM problems').fetchone()[0] == receipt['count']
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
                          VALUES('smoke-user','smoke-user','smoke@example.invalid','x','Synthetic User',1,1)""")
            db.execute("INSERT INTO sessions VALUES('smoke-session','smoke-user',1,'smoke-csrf','2999-01-01T00:00:00Z')")
        with closing(sqlite3.connect(build_dir / 'editorial.sqlite')) as db:
            draft_title = db.execute('SELECT title FROM editorial WHERE uid=?', (uid,)).fetchone()[0]
        os.environ.update({'SITE_ENV': 'test', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
                           'PROBLEM_RESEARCH_ACCESS': 'loopback',
                           'PROBLEM_EDITORIAL_DB': str(build_dir / 'editorial.sqlite'),
                           'PROBLEM_BODY_AUDIT_DB': str(build_dir / 'audit.sqlite')})
        for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB'):
            os.environ.pop(name, None)
        from fastapi.testclient import TestClient
        from site_app.internal_archive import app
        with TestClient(app) as client:
            assert client.get('/').status_code == 200
            assert client.get('/problems').status_code == 200
            page = client.get('/problems/' + uid)
            assert page.status_code == 200 and '围绕这个问题发起讨论' in page.text
            assert draft_title in html.unescape(page.text), 'selected Chinese draft is not shown'
            assert client.get('/problems/not-in-this-trial').status_code == 404
            client.cookies.set('session', 'smoke-session')
            compose = client.get(f'/internal/problems/{uid}/discuss')
            assert compose.status_code == 200
            intent = re.search(r'name="intentId" value="([^"]+)"', compose.text).group(1)
            response = client.post('/communities/research-problems/compose', follow_redirects=False,
                data={'writeCsrf': 'smoke-csrf', 'intentId': intent, 'problemUid': uid,
                      'topicKind': 'discussion', 'title': '合成测试讨论', 'sourceMarkdown': r'讨论公式 \(x^2\)。'})
            assert response.status_code == 303, (response.status_code, response.text[:500])
            with closing(sqlite3.connect(index)) as db:
                topic = db.execute('SELECT topic_id FROM topic_problems WHERE problem_uid=?', (uid,)).fetchone()[0]
            assert f'/discussions/{topic}' in client.get('/problems/' + uid).text
            reply = client.get(f'/discussions/{topic}/reply', params={'postNumber': 1})
            intent = re.search(r'name="intentId" value="([^"]+)"', reply.text).group(1)
            response = client.post(f'/discussions/{topic}/reply', follow_redirects=False,
                data={'writeCsrf': 'smoke-csrf', 'intentId': intent, 'postNumber': '1',
                      'excerpt': r'\(x^2\)', 'sourceMarkdown': r'回复公式 \(y^2\)。'})
            assert response.status_code == 303, (response.status_code, response.text[:500])
            with closing(sqlite3.connect(index)) as db:
                row = db.execute('SELECT source_markdown FROM posts WHERE topic_id=? AND post_number=2', (topic,)).fetchone()
                assert row and r'\(y^2\)' in row[0]
            client.cookies.clear()
            anonymous_discussion = client.get(f'/discussions/{topic}')
            anonymous_discussion_visible = (anonymous_discussion.status_code == 200 and
                                            '合成测试讨论' in anonymous_discussion.text)
        return {'scope': 'local_synthetic_test', 'candidate_count': receipt['count'], 'sample_uid': uid,
                'checks': ['home', 'catalog', 'real_candidate', 'missing_candidate', 'discussion', 'latex_reply'],
                'anonymous_discussion_visible': anonymous_discussion_visible}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build_dir', type=Path)
    print(json.dumps(smoke(parser.parse_args().build_dir.resolve(strict=True)), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
