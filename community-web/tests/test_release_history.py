"""Release history and rollback on a synthetic full-catalog database."""
from contextlib import closing
import importlib
import re
import sqlite3

from fastapi.testclient import TestClient
import pytest

from site_app.db import connect
from site_app.trial_editions import content_digest, current, reindex_edition
from site_app.writes import _now
from test_expert_review import desk, post, ready, visit
from test_trial_catalog_reading import reading


ROOT = '/staff/releases'
PATH = ROOT+'/a'
ROLL = PATH+'/rollback?base=3&target=2'


def revision(db, title, publish=True):
    base=current(db,'a')
    version=db.execute("SELECT max(version)+1 FROM trial_editions WHERE uid='a'").fetchone()[0]
    body='正文 '+title+' $x^2$'
    sha=content_digest(title,body)
    now=_now()
    db.execute("INSERT INTO trial_editions VALUES('a',?,?,?,?,?,?,?,?)",
               (version,base['version'],title,body,base['source_sha'],sha,'owner',now))
    db.execute("INSERT INTO trial_approvals VALUES('a',?,?,?,?,?)",(version,sha,'first','内部审核意见',now))
    if publish:
        db.execute("INSERT INTO trial_release_events VALUES('a',?,?,?,?)",(version,'pub','发布记录',now))
        db.execute("UPDATE trial_releases SET version=?,review='reviewed' WHERE uid='a'",(version,))
        reindex_edition(db,'a',title,body)


@pytest.fixture
def history(desk):
    c,folder=desk
    ready(c,'a',base=1)
    post(c,'pub','a','publish',5)
    with closing(connect(folder/'index.sqlite')) as db,db:
        revision(db,'第三版现行题名')
        revision(db,'未发布的保密提案',False)
    return c,folder


def form(c, path=ROLL):
    html=visit(c,'pub',path)
    fields={key:re.search('name="'+key+'" value="([^"]+)"',html)[1] for key in ('intent','base','target','seal')}
    return dict(fields,reason='恢复原有定义 <script>旧稿</script>',confirm='yes')


def send(c,data,status=303,who='pub',path=ROLL):
    r=c.post(path,data={'csrf':who,**data},headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status,(r.status_code,r.text[:160])
    if status==303:
        assert 'no-store' in r.headers['cache-control']
        return r.headers['location']
    return r.text


def test_seed_reading_separated_and_only_published_versions_selectable(desk):
    c,_=desk
    assert '暂无已审核发布' in visit(c,'pub',ROOT)
    assert '共 2 道题' in visit(c,'pub',ROOT+'?tab=pending')
    assert '只有一个读者可见版本' in visit(c,'pub',PATH)
    visit(c,'pub',PATH+'?left=123',404)
    visit(c,'pub',ROOT+'/added-id',404)
    visit(c,'pub',PATH+'/rollback?base=1&target=1',409)


def test_queue_review_integrity_comparison_and_authorization(history):
    c,_=history
    for url in (ROOT+'?q=第三版',ROOT+'?tab=multiple&q=@pub&page=1000'):
        assert '共 1 道题' in visit(c,'pub',url)
    html=visit(c,'pub',PATH+'?left=2&right=3')
    assert '第三版现行题名' in html and '新版名称' in html and '<mark>' in html
    assert '未发布的保密提案' not in html and '待审试读仅供对照' in html
    approval=visit(c,'pub',ROLL)
    assert '核对原文第 2 页与定义的依据' in approval and '内部审核意见' not in approval
    visit(c,'pub',PATH+'?left=4',404)
    visit(c,'pub',PATH+'/rollback?base=3&target=4',404)
    visit(c,'pub',PATH+'/rollback?base=3&target=1',409)
    for who in ('reader','owner','other'):
        for path in (ROOT,PATH,ROLL):
            visit(c,who,path,404)
        send(c,form(c),404,who)


def test_restore_immutable_replay_search_audit_and_restart(history):
    c,folder=history
    data=form(c)
    stale=form(c)
    result=send(c,data)
    assert send(c,data)==result
    assert '已完成回滚' in visit(c,'pub',result)
    assert '已完成回滚' not in visit(c,'both',result)
    assert '恢复原有定义' in send(c,stale,409)
    send(c,dict(data,reason='不同原因'),409)
    html=visit(c,'pub',PATH)
    assert '从 v3 回滚到 v2' in html and '<script>旧稿' not in html
    assert '新版名称' in visit(c,'reader','/search?q=新版名称')
    assert '第三版现行题名' not in visit(c,'reader','/problems/a')
    detail=visit(c,'reader','/problems/a')
    assert '人工核验正文' in detail and '恢复原有定义' not in detail and '内部审核意见' not in detail
    with closing(connect(folder/'index.sqlite')) as db:
        assert current(db,'a')['version']==5
        assert db.execute("SELECT count(*) FROM trial_release_events WHERE uid='a'").fetchone()[0]==4
        assert db.execute("SELECT count(*) FROM expert_rollbacks").fetchone()[0]==1
        assert db.execute("SELECT count(*) FROM campus_audit_log WHERE action='rollback' AND role='archive_publisher' AND version=5").fetchone()[0]==1
        assert db.execute("SELECT title FROM trial_editions WHERE uid='a' AND version=3").fetchone()[0]=='第三版现行题名'
        assert not db.execute('PRAGMA foreign_key_check').fetchone()
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app,base_url='https://trial.example.invalid') as restart:
        assert '人工核验正文' in visit(restart,'reader','/problems/a')
        redo=PATH+'/rollback?base=5&target=3'
        send(restart,form(restart,redo),path=redo)
        assert '第三版现行题名' in visit(restart,'reader','/problems/a')


def test_confirmation_is_bound_and_revocable(history):
    c,folder=history
    data=form(c)
    send(c,dict(data,csrf='bad'),403)
    send(c,dict(data,confirm=''),422)
    send(c,dict(data,reason=' '),422)
    send(c,dict(data,seal='fake'),409)
    send(c,dict(data,target='1'),409)
    send(c,data,409,'both')
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='pub'")
    send(c,data,404)
    with closing(connect(folder/'index.sqlite')) as db:
        assert current(db,'a')['version']==3


@pytest.mark.parametrize('change',['approval','formula','live'])
def test_change_during_formula_validation_fails_closed(history,change,monkeypatch):
    from site_app import problem_editorial_latex
    c,folder=history
    data=form(c)
    def alter(items):
        with closing(connect(folder/'index.sqlite')) as db,db:
            if change=='approval':
                db.execute("DELETE FROM trial_approvals WHERE uid='a' AND version=2")
            if change=='live':
                revision(db,'同时发布的新版本')
        return {key:dict(warning=int(change=='formula'),fallbacks=0) for key,_,_ in items}
    monkeypatch.setattr(problem_editorial_latex,'render_many',alter)
    send(c,data,422 if change=='formula' else 409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert current(db,'a')['version']==(5 if change=='live' else 3)
        assert not db.execute('SELECT 1 FROM expert_rollbacks').fetchone()


def test_failure_rolls_back_and_restoring_older_content_does_not_inherit_future_source(desk,monkeypatch):
    from site_app import release_history
    c,folder=desk
    with closing(connect(folder/'index.sqlite')) as db,db:
        revision(db,'早于入库的版本')
    ready(c,'a',base=2)
    post(c,'pub','a','publish',5)
    data=form(c)
    def fail(*args):
        raise sqlite3.OperationalError('index failed')
    with monkeypatch.context() as patch:
        patch.setattr(release_history,'reindex_edition',fail)
        with pytest.raises(sqlite3.OperationalError):
            send(c,data)
    with closing(connect(folder/'index.sqlite')) as db:
        assert current(db,'a')['version']==3
        assert not db.execute('SELECT 1 FROM expert_rollbacks').fetchone()
    send(c,data)
    assert '作者，论文第 2 页' not in visit(c,'reader','/problems/a')
