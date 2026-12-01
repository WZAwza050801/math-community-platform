import importlib
import re
import sqlite3

import pytest

from site_app.db import init_db
from site_app.research_bootstrap_l188 import bootstrap


def make_site(path):
    init_db(path)
    with sqlite3.connect(path) as db:
        db.executescript('''
          CREATE TABLE research_meta (uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
             statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
          CREATE TABLE research_cards (id TEXT,canonical_uid TEXT);
          CREATE TABLE research_events (id INTEGER,uid TEXT,kind TEXT,year TEXT,source_card TEXT,source_arxiv TEXT,source_url TEXT);
          INSERT INTO problems VALUES('p1','Title','Original statement','','pending_verification','overall',NULL,'[]');
          INSERT INTO research_meta(uid,rep_card) VALUES('p1','c1');
          INSERT INTO research_cards VALUES('c1','p1');
          INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
            VALUES('student','student','student@example.org','x','Student',1,1);
          INSERT INTO sessions VALUES('student-session','student',1,'student-csrf','2999-01-01T00:00:00Z');
        ''')


def test_discussion_bootstrap_rejects_unrelated_site_and_conflict(tmp_path):
    unrelated = tmp_path / 'unrelated.sqlite'
    init_db(unrelated)
    with pytest.raises(ValueError, match='internal research index'):
        bootstrap(unrelated)
    site = tmp_path / 'site.sqlite'
    make_site(site)
    assert bootstrap(site)['created']
    assert not bootstrap(site)['created']
    with sqlite3.connect(site) as db:
        db.execute("UPDATE communities SET slug='different' WHERE id='research-problems-l188'")
    with pytest.raises(ValueError, match='conflicts'):
        bootstrap(site)


def test_create_discussion_from_problem_and_quote_reply(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    site = tmp_path / 'site.sqlite'
    make_site(site)
    bootstrap(site)
    for key, value in {'SITE_ENV': 'test', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(site),
                       'PROBLEM_RESEARCH_ACCESS': 'loopback'}.items():
        monkeypatch.setenv(key, value)
    for key in ('PROBLEM_EDITORIAL_DB', 'PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB'):
        monkeypatch.delenv(key, raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        assert client.get('/internal/problems/p1/discuss', follow_redirects=False).status_code == 303
        client.cookies.set('session', 'student-session')
        assert client.get('/internal/problems/missing/discuss').status_code == 404
        problem = client.get('/problems/p1')
        assert '围绕这个问题发起讨论' in problem.text
        compose = client.get('/internal/problems/p1/discuss')
        assert compose.status_code == 200 and 'name="problemUid" value="p1"' in compose.text
        intent = re.search(r'name="intentId" value="([^"]+)"', compose.text).group(1)
        data = {'writeCsrf': 'student-csrf', 'intentId': intent, 'problemUid': 'p1', 'topicKind': 'discussion',
                'title': 'Discussion', 'sourceMarkdown': r'Consider \(x^2\).'}
        assert client.post('/communities/research-problems/compose', data=data, follow_redirects=False).status_code == 303
        with sqlite3.connect(site) as db:
            topic_id = db.execute("SELECT topic_id FROM topic_problems WHERE problem_uid='p1'").fetchone()[0]
        assert f'/discussions/{topic_id}' in client.get('/problems/p1').text
        reply = client.get(f'/discussions/{topic_id}/reply', params={'postNumber': 1})
        reply_intent = re.search(r'name="intentId" value="([^"]+)"', reply.text).group(1)
        response = client.post(f'/discussions/{topic_id}/reply', data={'writeCsrf': 'student-csrf',
            'intentId': reply_intent, 'postNumber': '1', 'excerpt': r'\(x^2\)', 'sourceMarkdown': r'Why \(x^2\)?'}, follow_redirects=False)
        assert response.status_code == 303
        with sqlite3.connect(site) as db:
            quote = db.execute('SELECT quote_topic_id,quote_post_number,quote_excerpt FROM posts WHERE topic_id=? AND post_number=2', (topic_id,)).fetchone()
            assert quote == (topic_id, 1, r'\(x^2\)')
