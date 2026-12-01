import importlib
import re
import sqlite3

import pytest

from site_app.problem_editorial_store import digest
from site_app.research_review_l188 import add, initialize, list_for_problem


def test_card_reviews_are_separate_versioned_and_retry_safe(tmp_path):
    from site_app.research_card_review_l188 import add_card, initialize_cards, list_for_card
    path = tmp_path / 'reviews.sqlite'
    initialize(path)
    add(path, 'c1', 'teacher', 'a' * 20, 'comment', '规范问题意见', 'a' * 64, 1)
    assert initialize_cards(path) is False
    assert add_card(path, 'c1', 'teacher', 'b' * 20, 'needs_revision', '题卡意见', 'b' * 64) == (1, False)
    assert add_card(path, 'c1', 'teacher', 'b' * 20, 'needs_revision', '题卡意见', 'b' * 64) == (1, True)
    with pytest.raises(ValueError):
        add_card(path, 'c1', 'teacher', 'b' * 20, 'comment', '另一条', 'b' * 64)
    assert len(list_for_problem(path, 'c1')) == 1 and len(list_for_card(path, 'c1')) == 1
    assert not (tmp_path / 'missing.sqlite').exists()
    with pytest.raises(FileNotFoundError):
        initialize_cards(tmp_path / 'missing.sqlite')


def test_card_review_web_permission_version_and_draft_retention(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from site_app.db import init_db
    from site_app.research_card_review_l188 import initialize_cards, list_for_card

    index, review = tmp_path/'index.sqlite', tmp_path/'review.sqlite'
    init_db(index)
    with sqlite3.connect(index) as db:
        db.executescript('''
          CREATE TABLE research_meta (uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
             statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
          CREATE TABLE research_cards (id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,label TEXT,paper_status TEXT,
             flagged INTEGER,source_title TEXT,source_url TEXT,source_year INTEGER,source_dataset TEXT,source_id TEXT,source_license TEXT);
          CREATE TABLE research_suggestions (card_id TEXT,canonical_uid TEXT,other_card TEXT,verdict TEXT,source TEXT);
          INSERT INTO research_cards VALUES('c1',NULL,'Original card $x$','open_problem','external_open',0,'Paper',NULL,2020,NULL,NULL,NULL);
          INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
            VALUES('teacher','teacher','teacher@example.org','x','Teacher',1,1),
                  ('teacher2','teacher2','teacher2@example.org','x','Teacher 2',1,1),
                  ('outsider','outsider','outsider@example.org','x','Outsider',0,1);
          INSERT INTO sessions VALUES('teacher-session','teacher',1,'teacher-csrf','2999-01-01T00:00:00Z'),
                                     ('teacher2-session','teacher2',1,'teacher2-csrf','2999-01-01T00:00:00Z'),
                                     ('outsider-session','outsider',1,'outsider-csrf','2999-01-01T00:00:00Z');
        ''')
    initialize(review); initialize_cards(review)
    for key, value in {'SITE_ENV':'test', 'DEMO_FIXTURES':'0', 'COMMUNITY_DB':str(index), 'PROBLEM_REVIEW_DB':str(review),
                       'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():monkeypatch.setenv(key,value)
    monkeypatch.delenv('PROBLEM_EDITORIAL_DB',raising=False);monkeypatch.delenv('PROBLEM_METADATA_DB',raising=False)
    import site_app.internal_archive as module
    module=importlib.reload(module)
    with TestClient(module.app) as client:
        client.cookies.set('session','teacher-session')
        page=client.get('/internal/cards/c1')
        assert page.status_code==200 and '题卡审校' in page.text and '原库未关联规范问题编号' in page.text
        assert '原始陈述 · 尚未整理，公式与数学内容待核对' in page.text
        assert '来源标题：Paper' in page.text
        with sqlite3.connect(index) as db:
            db.execute('UPDATE research_cards SET source_title=? WHERE id=?',('<mml:math>unparsed</mml:math>','c1'))
        markup_page=client.get('/internal/cards/c1').text
        assert '<h1 data-problem-math>c1</h1>' in markup_page
        assert '查看来源标题原始标记' in markup_page and '&lt;mml:math&gt;unparsed&lt;/mml:math&gt;' in markup_page
        with sqlite3.connect(index) as db:
            db.execute('UPDATE research_cards SET source_title=? WHERE id=?',('Paper','c1'))
        assert '外部问题记录' in page.text and '原库分类：归类为开放（待核对）' in page.text
        card_list = client.get('/internal/cards').text
        assert '外部问题记录' in card_list and '原库分类：归类为开放（待核对）' in card_list
        assert '外部来源记为开放' not in card_list
        assert '论文时点：外部来源记为开放' not in page.text
        def hidden(name):return re.search(fr'name="{name}" value="([^"]+)"',page.text).group(1)
        payload={name:hidden(name) for name in ('csrf','reviewer','intent','source_hash','revision')}
        assert payload['source_hash']==digest('Original card $x$') and payload['revision']=='0'
        payload.update(kind='needs_revision',body='请核对 <script> 条件')
        wrong=client.post('/internal/cards/c1/review',data={**payload,'csrf':'bad'})
        assert wrong.status_code==403 and '&lt;script&gt;' in wrong.text
        client.cookies.set('session','outsider-session')
        assert client.post('/internal/cards/c1/review',data={**payload,'csrf':'outsider-csrf'}).status_code==403
        client.cookies.set('session','teacher2-session')
        switched=client.post('/internal/cards/c1/review',data=payload)
        assert switched.status_code==409 and '请复制以下尚未提交' in switched.text
        client.cookies.set('session','teacher-session')
        assert client.post('/internal/cards/c1/review',data=payload,follow_redirects=False).status_code==303
        assert client.post('/internal/cards/c1/review',data=payload,follow_redirects=False).status_code==303
        assert len(list_for_card(review,'c1'))==1
        shown=client.get('/internal/cards/c1')
        assert '&lt;script&gt;' in shown.text and '<script> 条件' not in shown.text
        client.cookies.set('session','outsider-session')
        assert '请核对 &lt;script&gt; 条件' not in client.get('/internal/cards/c1').text
        client.cookies.clear()
        assert '请核对 &lt;script&gt; 条件' not in client.get('/internal/cards/c1').text
        client.cookies.set('session','teacher-session')
        with sqlite3.connect(index) as db:db.execute("UPDATE research_cards SET statement='Changed original' WHERE id='c1'")
        assert client.post('/internal/cards/c1/review',data=payload,follow_redirects=False).status_code==303
        conflict=client.post('/internal/cards/c1/review',data={**payload,'intent':'z'*20})
        assert conflict.status_code==409 and '请核对 &lt;script&gt; 条件' in conflict.text
        assert '题卡原文已更新，请重新核对' in conflict.text
        assert len(list_for_card(review,'c1'))==1
        page=client.get('/internal/cards/c1')
        current={name:hidden(name) for name in ('csrf','reviewer','intent','source_hash','revision')}
        current.update(kind='comment',body='不要丢失这条意见')
        bad_revision=client.post('/internal/cards/c1/review',data={**current,'revision':'1'})
        assert bad_revision.status_code==422 and '不要丢失这条意见' in bad_revision.text
        monkeypatch.setenv('PROBLEM_REVIEW_DB',str(tmp_path/'missing.sqlite'))
        failed=client.post('/internal/cards/c1/review',data=current)
        assert failed.status_code==503 and '不要丢失这条意见' in failed.text
        assert not (tmp_path/'missing.sqlite').exists()


def test_migration_refuses_unrelated_or_invalid_database(tmp_path):
    from site_app.research_card_review_l188 import initialize_cards
    unrelated=tmp_path/'other.sqlite'
    with sqlite3.connect(unrelated) as db:db.execute('CREATE TABLE unrelated(x)')
    with pytest.raises(ValueError,match='existing research review'):
        initialize_cards(unrelated)
    path=tmp_path/'reviews.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE research_reviews(id INTEGER)')
        db.execute('CREATE TABLE research_card_reviews(id INTEGER)')
    with pytest.raises(ValueError,match='schema'):
        initialize_cards(path)


def test_old_review_database_migrates_without_modifying_existing_notes(tmp_path):
    from site_app.research_card_review_l188 import initialize_cards,list_for_card
    path=tmp_path/'legacy.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE research_reviews(id INTEGER PRIMARY KEY,body TEXT)')
        db.execute("INSERT INTO research_reviews VALUES(1,'existing note')")
    assert initialize_cards(path) is True and initialize_cards(path) is False
    assert list_for_card(path,'c1')==[]
    with sqlite3.connect(path) as db:assert db.execute('SELECT body FROM research_reviews').fetchone()==('existing note',)


def test_unlinked_cards_can_filter_by_source_bound_msc(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from test_research_metadata_l188 import make_snapshot
    from site_app.internal_archive_builder import build
    from site_app.research_metadata_l188 import project
    source,metadata,index=[tmp_path/name for name in ('source.sqlite','metadata.sqlite','index.sqlite')]
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict); CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);
          INSERT INTO problems(id,canonical_uid,self_contained,msc_primary,msc_secondary_json)
          VALUES('c2',NULL,'Unlinked algebra','14A05','["11M32"]'),('c3',NULL,'Unlinked geometry','53C44','invalid json');''')
        db.executemany('INSERT INTO problems(id,canonical_uid,self_contained,msc_primary) VALUES(?,NULL,?,?)',
                       [(f'u{i:02}',f'Algebra card {i}','14A05') for i in range(55)])
    project(source,metadata);build(source,index)
    for key,value in {'SITE_ENV':'test','DEMO_FIXTURES':'0','COMMUNITY_DB':str(index),'PROBLEM_METADATA_DB':str(metadata),
                      'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():monkeypatch.setenv(key,value)
    monkeypatch.delenv('PROBLEM_EDITORIAL_DB',raising=False);monkeypatch.delenv('PROBLEM_REVIEW_DB',raising=False)
    import site_app.internal_archive as module
    module=importlib.reload(module)
    with TestClient(module.app) as client:
        primary=client.get('/internal/cards',params={'unlinked':1,'msc':'14'})
        assert primary.status_code==200 and 'c2' in primary.text and 'c3' not in primary.text
        import html
        next_link=re.search(r'<a href="([^"]+)">下一页</a>',primary.text).group(1)
        next_page=client.get('/internal/cards'+html.unescape(next_link))
        assert next_page.status_code==200 and 'u54' in next_page.text and 'msc=14' in next_link
        secondary=client.get('/internal/cards',params={'unlinked':1,'msc':'11'})
        assert secondary.status_code==200 and 'c2' in secondary.text and 'c3' not in secondary.text
        assert client.get('/internal/cards',params={'msc':'14%'}).status_code==422
        with sqlite3.connect(index) as db:db.execute("UPDATE research_cards SET statement='changed' WHERE id='c2'")
        assert 'c2' not in client.get('/internal/cards',params={'unlinked':1,'msc':'14'}).text
        with sqlite3.connect(index) as db:db.execute("UPDATE research_cards SET statement='Unlinked algebra',canonical_uid='p1' WHERE id='c2'")
        assert 'c2' not in client.get('/internal/cards',params={'msc':'14'}).text
        monkeypatch.setenv('PROBLEM_METADATA_DB',str(tmp_path/'missing.sqlite'))
        assert client.get('/internal/cards',params={'msc':'14'}).status_code==503
        assert not (tmp_path/'missing.sqlite').exists()


def test_card_review_migration_preserves_raw_receipts_and_binds_draft_content(tmp_path):
    from site_app.research_card_review_l188 import add_card, card_receipt, initialize_cards, list_for_card
    from site_app.research_review_l188 import payload_digest
    path = tmp_path/'legacy.sqlite'
    source_hash = digest('Original')
    _, payload = payload_digest('c1','teacher','a'*20,'comment','Old raw review',source_hash,0)
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE research_reviews(id INTEGER PRIMARY KEY);
          CREATE TABLE research_card_reviews(id INTEGER PRIMARY KEY,card_id TEXT NOT NULL,actor_id TEXT NOT NULL,
            intent_id TEXT NOT NULL,payload_hash TEXT NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL,
            source_hash TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(actor_id,intent_id));''')
        db.execute('''INSERT INTO research_card_reviews(card_id,actor_id,intent_id,payload_hash,kind,body,source_hash)
                      VALUES(?,?,?,?,?,?,?)''',('c1','teacher','a'*20,payload,'comment','Old raw review',source_hash))
    assert initialize_cards(path) is True and initialize_cards(path) is False
    old = list_for_card(path,'c1')[0]
    assert old['body']=='Old raw review' and old['draft_revision']==0 and old['draft_hash']==''
    assert card_receipt(path,'c1','teacher','a'*20,'comment','Old raw review',source_hash)==old['id']
    revision_hash=digest('draft title and content')
    assert add_card(path,'c1','teacher','b'*20,'consistent','Draft review',source_hash,1,revision_hash)==(1,False)
    assert add_card(path,'c1','teacher','b'*20,'consistent','Draft review',source_hash,1,revision_hash)==(1,True)
    with pytest.raises(ValueError):
        add_card(path,'c1','teacher','a'*20,'consistent','Draft review',source_hash,1,revision_hash)
    with pytest.raises(ValueError):
        add_card(path,'c1','teacher','b'*20,'comment','Raw review',source_hash)
    with pytest.raises(ValueError):
        add_card(path,'c1','teacher','b'*20,'consistent','Draft review',source_hash,1,digest('different'))
    with pytest.raises(ValueError):
        add_card(path,'c1','teacher','c'*20,'comment','Invalid',source_hash,0,revision_hash)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT body FROM research_card_reviews').fetchall()==[('Old raw review',)]
        assert db.execute('SELECT body FROM research_card_draft_reviews').fetchall()==[('Draft review',)]


def test_card_review_tracks_actual_displayed_draft_and_preserves_conflict(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from site_app.db import init_db
    from site_app.problem_editorial_store import MARKER
    from site_app.research_card_editorial_l188 import initialize as init_drafts,save_card_draft
    from site_app.research_card_review_l188 import add_card,list_for_card

    site,editorial,review=[tmp_path/x for x in ('site.sqlite','editorial.sqlite','review.sqlite')]
    init_db(site)
    with sqlite3.connect(site) as db:
        db.executescript('''CREATE TABLE research_meta(uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
             statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
          CREATE TABLE research_cards(id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,label TEXT,paper_status TEXT,
             flagged INTEGER,source_title TEXT,source_url TEXT,source_year INTEGER,source_dataset TEXT,source_id TEXT,source_license TEXT);
          CREATE TABLE research_suggestions(card_id TEXT,canonical_uid TEXT,other_card TEXT,verdict TEXT,source TEXT);
          INSERT INTO research_cards VALUES('c1',NULL,'Original $x$','real_open','open_at_paper_time',0,'Paper',NULL,2020,NULL,NULL,NULL);
          INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified)
            VALUES('teacher','teacher','teacher@example.org','x','Teacher',1,1);
          INSERT INTO sessions VALUES('teacher-session','teacher',1,'teacher-csrf','2999-01-01T00:00:00Z');''')
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT PRIMARY KEY)');db.execute('CREATE TABLE editorial_history(uid TEXT,revision INTEGER)')
    init_drafts(editorial);initialize(review)
    source_hash=digest('Original $x$');md=MARKER+'\n## First title\n\nFirst $x$'
    save_card_draft(site,editorial,'c1',source_hash,'First title',md,'manual','test',0)
    add_card(review,'c1','teacher','r'*20,'comment','Original-only note',source_hash)
    for key,value in {'SITE_ENV':'test','DEMO_FIXTURES':'0','COMMUNITY_DB':str(site),
      'PROBLEM_REVIEW_DB':str(review),'PROBLEM_EDITORIAL_DB':str(editorial),'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv('PROBLEM_METADATA_DB',raising=False)
    import site_app.internal_archive as module
    module=importlib.reload(module)
    with TestClient(module.app) as client:
        client.cookies.set('session','teacher-session')
        page=client.get('/internal/cards/c1')
        assert '本次意见对应阅读稿第 1 版' in page.text and '原始题卡意见' in page.text
        def hidden(name):return re.search(fr'name="{name}" value="([^"]+)"',page.text).group(1)
        payload={name:hidden(name) for name in ('csrf','reviewer','intent','source_hash','revision')}
        assert re.fullmatch(r'1:[0-9a-f]{64}',payload['revision'])
        payload.update(kind='needs_revision',body='Check the displayed formula')
        assert client.post('/internal/cards/c1/review',data=payload,follow_redirects=False).status_code==303
        assert client.post('/internal/cards/c1/review',data=payload,follow_redirects=False).status_code==303
        assert len(list_for_card(review,'c1'))==2
        client.cookies.clear()
        assert 'Check the displayed formula' not in client.get('/internal/cards/c1').text
        client.cookies.set('session','teacher-session')
        save_card_draft(site,editorial,'c1',source_hash,'Second title',MARKER+'\n## Second title\n\nSecond $x$','manual','test',1)
        assert client.post('/internal/cards/c1/review',data=payload,follow_redirects=False).status_code==303
        conflict=client.post('/internal/cards/c1/review',data={**payload,'intent':'s'*20})
        assert conflict.status_code==409 and 'Check the displayed formula' in conflict.text
        assert '阅读稿已更新，请重新核对' in conflict.text
        assert '这份未提交意见对应旧版本' in conflict.text
        page=client.get('/internal/cards/c1')
        second={name:hidden(name) for name in ('csrf','reviewer','intent','source_hash','revision')}
        second.update(kind='comment',body='Same revision changed')
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE card_editorial_history SET markdown='changed without revision' WHERE card_id='c1' AND revision=2")
        conflict=client.post('/internal/cards/c1/review',data=second)
        assert conflict.status_code==409 and 'Same revision changed' in conflict.text
        with sqlite3.connect(site) as db:db.execute("UPDATE research_cards SET statement='Changed original' WHERE id='c1'")
        changed=client.get('/internal/cards/c1')
        assert '原始题卡意见' in changed.text and '题卡原文已更新' in changed.text
        assert '本次意见对应当前原始题卡' in changed.text
