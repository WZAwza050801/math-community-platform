import sqlite3
import importlib
import re

import pytest

from site_app.research_review_l188 import add, initialize, list_for_problem


def test_reviews_are_append_only_versioned_and_retry_safe(tmp_path):
    path = tmp_path / 'reviews.sqlite'
    initialize(path)
    first = add(path, 'p1', 'teacher', 'a' * 20, 'needs_revision', '请核对条件', 'f' * 64, 3)
    assert first == (1, False)
    assert add(path, 'p1', 'teacher', 'a' * 20, 'needs_revision', '请核对条件', 'f' * 64, 3) == (1, True)
    with pytest.raises(ValueError, match='不同意见'):
        add(path, 'p1', 'teacher', 'a' * 20, 'consistent', '另一个判断', 'f' * 64, 3)
    add(path, 'p1', 'student', 'b' * 20, 'comment', '补充一条', 'e' * 64, 4)
    reviews = list_for_problem(path, 'p1')
    assert [(r['actor_id'], r['source_hash'], r['draft_revision']) for r in reviews] == [
        ('student', 'e' * 64, 4), ('teacher', 'f' * 64, 3)]
    assert list_for_problem(path, 'missing') == []
    with pytest.raises(FileExistsError):
        initialize(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM research_reviews').fetchone()[0] == 2


@pytest.mark.parametrize('kind,body,source_hash,revision', [
    ('invalid', '内容', 'a' * 64, 1), ('comment', ' ', 'a' * 64, 1),
    ('comment', 'x' * 5001, 'a' * 64, 1), ('comment', '内容', 'not-a-hash', 1),
    ('comment', '内容', 'a' * 64, -1),
])
def test_invalid_review_is_rejected(tmp_path, kind, body, source_hash, revision):
    path = tmp_path / 'reviews.sqlite'
    initialize(path)
    with pytest.raises(ValueError):
        add(path, 'p1', 'student', 'c' * 20, kind, body, source_hash, revision)
    assert list_for_problem(path, 'p1') == []


def test_review_web_permissions_version_binding_and_retained_input(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from site_app.db import init_db
    from site_app.problem_editorial_store import digest, initialize as initialize_editorial, save_draft

    index, editorial, review = [tmp_path / name for name in ('index.sqlite', 'editorial.sqlite', 'review.sqlite')]
    init_db(index)
    with sqlite3.connect(index) as db:
        db.executescript('''
          CREATE TABLE research_meta (uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
             statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
          CREATE TABLE research_cards (id TEXT,canonical_uid TEXT);
          CREATE TABLE research_events (id INTEGER,uid TEXT,kind TEXT,year TEXT,source_card TEXT,source_arxiv TEXT,source_url TEXT);
          INSERT INTO problems VALUES('p1','Title','Original statement','','pending_verification','overall',NULL,'[]');
          INSERT INTO research_meta(uid,rep_card) VALUES('p1','c1');
          INSERT INTO research_cards VALUES('c1','p1');
          INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
            VALUES('teacher','teacher','teacher@example.org','x','Teacher',1,1),
                  ('teacher2','teacher2','teacher2@example.org','x','Teacher 2',1,1),
                  ('outsider','outsider','outsider@example.org','x','Outsider',0,1);
          INSERT INTO sessions VALUES('teacher-session','teacher',1,'teacher-csrf','2999-01-01T00:00:00Z'),
                                     ('teacher2-session','teacher2',1,'teacher2-csrf','2999-01-01T00:00:00Z'),
                                     ('outsider-session','outsider',1,'outsider-csrf','2999-01-01T00:00:00Z');
        ''')
    initialize_editorial(index, editorial)
    save_draft(editorial, 'p1', digest('Original statement'), 'Title',
               '<!-- problem-markdown-v1 -->\n## Title\n\nA draft.', 'machine', status='pending_review')
    initialize(review)
    for key, value in {'SITE_ENV': 'test', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
                       'PROBLEM_EDITORIAL_DB': str(editorial), 'PROBLEM_REVIEW_DB': str(review)}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('PROBLEM_METADATA_DB', raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        client.cookies.set('session', 'teacher-session')
        page = client.get('/internal/editorial/p1')
        def hidden(name):
            return re.search(fr'name="{name}" value="([^"]+)"', page.text).group(1)
        payload = {name: hidden(name) for name in ('csrf', 'reviewer', 'intent', 'source_hash', 'revision')}
        payload.update(kind='needs_revision', body='请核对 <script> 条件')
        wrong = client.post('/internal/editorial/p1/review', data={**payload, 'csrf': 'wrong'})
        assert wrong.status_code == 403 and '&lt;script&gt;' in wrong.text
        client.cookies.set('session', 'outsider-session')
        denied = client.post('/internal/editorial/p1/review', data={**payload, 'csrf': 'outsider-csrf'})
        assert denied.status_code == 403 and '请复制以下尚未提交' in denied.text
        client.cookies.set('session', 'teacher2-session')
        switched = client.post('/internal/editorial/p1/review', data=payload)
        assert switched.status_code == 409 and '请复制以下尚未提交' in switched.text
        assert 'data-review-draft=' not in switched.text
        assert len(list_for_problem(review, 'p1')) == 0
        client.cookies.set('session', 'teacher-session')
        assert client.post('/internal/editorial/p1/review', data=payload, follow_redirects=False).status_code == 303
        assert client.post('/internal/editorial/p1/review', data=payload, follow_redirects=False).status_code == 303
        shown = client.get('/internal/editorial/p1')
        assert '&lt;script&gt;' in shown.text and '<script> 条件' not in shown.text
        assert len(list_for_problem(review, 'p1')) == 1
        save_draft(editorial, 'p1', digest('Original statement'), 'Title',
                   '<!-- problem-markdown-v1 -->\n## Title\n\nNew draft.', 'machine', expected_revision=1, status='pending_review')
        assert client.post('/internal/editorial/p1/review', data=payload, follow_redirects=False).status_code == 303
        conflict = client.post('/internal/editorial/p1/review', data={**payload, 'intent': 'z' * 20})
        assert conflict.status_code == 409 and '请核对 &lt;script&gt; 条件' in conflict.text
        assert '原文或稿件已更新，请重新核对' in conflict.text
        assert len(list_for_problem(review, 'p1')) == 1
        save_draft(editorial, 'p1', digest('Original statement'), 'Title',
                   '<!-- problem-markdown-v1 -->\n## Title\n\nAnother draft.', 'machine', expected_revision=2, status='pending_review')
        payload['revision'] = '3'
        payload['intent'] = 'w' * 20
        monkeypatch.setenv('PROBLEM_REVIEW_DB', str(tmp_path / 'missing.sqlite'))
        failed = client.post('/internal/editorial/p1/review', data=payload)
        assert failed.status_code == 503 and '请核对 &lt;script&gt; 条件' in failed.text
        assert not (tmp_path / 'missing.sqlite').exists()
