"""Member catalog joins, hidden drafts, correction priority and account boundaries."""
from contextlib import closing

from site_app.db import connect
from test_trial_catalog_reading import reading
from test_expert_review import BASE, desk, visit, post, ready


def test_campus_reading_assets(desk):
    client,_ = desk
    home = visit(client,'reader','/')
    assert 'id="home-hero-title"' in home and 'campus-reading.css' in home
    for url in ('/problems/a','/audit-problems/added-id'):
        page = visit(client,'reader',url)
        assert 'campus-reading.css' in page and 'campus-reading.js' in page
        assert 'class="math-scroll-note" hidden' in page
        assert 'data-problem-statement-source' in page and 'problem-math.js' in page
    assert 'campus-reading.js' not in visit(client,'reader','/problems')


def test_paper_math_display_keeps_original_title(desk):
    client,folder=desk
    title = 'Metric $&amp;#92;mathbb{R}$'
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("INSERT INTO sources VALUES('math-title','a',?,'p.1','')",(title,))
    assert r'Metric $\mathbb{R}$' in visit(client,'reader','/problems/a')
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT title FROM sources WHERE id='math-title'").fetchone()[0]==title


def test_join_search_and_filters(desk):
    client, _ = desk
    content = visit(client,'reader','/problems')
    assert '找到 4 道题' in content
    assert content.count('class="problem-list-id"') == 4
    assert '/audit-problems/added-id' in content
    assert '找到 1 道题' in visit(client,'reader','/problems?group=added')
    assert '找到 1 道题' in visit(client,'reader','/problems?group=candidate')
    assert '找到 2 道题' in visit(client,'reader','/problems?group=base')
    assert '找到 0 道题' in visit(client,'reader','/problems?group=added&year_from=2001')
    assert '找到 0 道题' in visit(client,'reader','/problems?group=candidate&status=discussed')
    assert '找到 1 道题' in visit(client,'reader','/problems?q=新问题')
    assert '找到 1 道题' in visit(client,'reader','/problems?direction=53d&group=added')
    for q in ('新问题','added-id'):
        page = visit(client,'reader','/search?q='+q)
        assert '/audit-problems/added-id' in page and '审校试读' in page
    assert '/audit-problems/added-id' not in visit(client,'reader','/search?scope=news&q=新问题')
    assert '共 4 题' in visit(client,'owner',BASE)
    assert '题库' in visit(client,'reader','/')
    assert '权限与题库' in visit(client,'other','/staff/workbench')
    assert '权限与题库' not in visit(client,'reader','/staff/workbench',404)
    client.cookies.clear()
    assert '新问题' not in client.get('/').text
    assert client.get('/problems?q=新问题',follow_redirects=False).status_code==303


def test_revisions_are_bound_to_exact_release(desk):
    client, folder = desk
    library = client.app.state.campus_library
    with closing(connect(folder/'index.sqlite')) as db:
        sha=db.execute("SELECT content_sha FROM trial_editions JOIN trial_releases USING(uid,version) WHERE uid='a'").fetchone()[0]
    library.revisions['a'] = dict(base=sha,severity='P2',issues=1)
    assert '找到 1 道题' in visit(client,'reader','/problems?group=revision')
    assert '共 1 题' in visit(client,'owner',BASE+'?revised=1')
    assert '对照原稿' in visit(client,'reader','/problems/a')
    assert '阅读修订稿' in visit(client,'reader','/problems/a?edition=original')
    library.revisions['a']['base']='changed'
    assert '对照原稿' not in visit(client,'reader','/problems/a')
    assert '找到 0 道题' in visit(client,'reader','/problems?group=revision')


def test_admission_and_revocation(desk):
    client, folder = desk
    ready(client)
    post(client,'pub','added-id','publish',5)
    content = visit(client,'reader','/problems')
    assert '找到 4 道题' in content and '/audit-problems/added-id' not in content
    assert '/problems/added-id' in content
    assert '/audit-problems/added-id' not in visit(client,'reader','/search?q=新问题')
    with closing(connect(folder/'index.sqlite')) as db, db:
        db.execute("UPDATE users SET email_verified=0 WHERE handle='reader'")
    for path in ('/problems','/search?q=新问题','/audit-problems/added-id'):
        visit(client,'reader',path,403)


def test_operator_roles_are_explicit_and_revocable(desk):
    import pytest
    from scripts.campus_roles import change

    client, folder = desk
    with closing(connect(folder/'index.sqlite')) as db:
        assert change(db,'reader','grant',['staff'])['applied'] is False
        assert visit(client,'reader','/staff/workbench',404)
        with pytest.raises(ValueError):
            change(db,'nonexistent','grant',['staff'],True)
        assert change(db,'reader','grant',['staff','news_editor'],True)['after']==['news_editor','staff']
        assert not db.execute("SELECT 1 FROM sessions WHERE forum_user_id='reader'").fetchone()
        with db:
            db.execute("INSERT INTO sessions VALUES('reader','reader',1,'reader','2999-01-01T00:00:00Z')")
        assert '权限与题库' in visit(client,'reader','/staff/workbench')
        visit(client,'reader',BASE,404)
        assert change(db,'reader','revoke',['staff'],True)['after']==['news_editor']
        with db:
            db.execute("UPDATE users SET email_verified=0 WHERE handle='reader'")
        with pytest.raises(ValueError):
            change(db,'reader','grant',['staff'],True)
