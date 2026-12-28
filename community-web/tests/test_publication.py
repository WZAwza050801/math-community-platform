"""Publisher queue and both final decisions on a disposable campus database."""
from contextlib import closing
import secrets

import pytest

from site_app.db import connect
from test_expert_review import BASE, confirmation, desk, post, ready, submit, visit
from test_trial_catalog_reading import reading


ROOT = '/staff/publication'
UID = 'added-id'
DETAIL = ROOT+'/'+UID
CONFIRM = DETAIL+'/confirm'


def send(c,who,data,status=303,path=CONFIRM):
    r = c.post(path,data={'csrf':who,**data},headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status,(r.status_code,r.text[:180])
    if status==303:
        assert 'no-store' in r.headers['cache-control']
        return r.headers['location']
    return r.text


def approval(c):
    return dict(confirmation(c,'pub',UID),action='publish',revision='5',reason='已复查主审稿及两份意见')


def rejection():
    return dict(action='return',revision='5',draft='1',intent=secrets.token_hex(16),reason='请核对第 3 条的边界条件')


def test_queue_exact_votes_visibility_and_publication_receipt(desk):
    c,folder = desk
    assert '暂时没有待发布' in visit(c,'pub',ROOT)
    post(c,'owner',UID,'claim',1)
    submit(c)
    post(c,'first',UID,'agree',3,reason='独立意见甲 <script>alert(1)</script>')
    assert '暂时没有待发布' in visit(c,'pub',ROOT)
    visit(c,'pub',DETAIL,409)
    post(c,'second',UID,'agree',4,reason='独立意见乙')
    for who in ('reader','owner','first','other'):
        for path in (ROOT,DETAIL,CONFIRM):
            visit(c,who,path,404)
        send(c,who,rejection(),404,DETAIL+'/return')
        send(c,who,approval(c),404)
    assert '共 1 道题' in visit(c,'pub',ROOT+'?scope=new&q=新版名称&page=99999')
    assert '共 1 道题' in visit(c,'pub',ROOT+'?q=@owner')
    assert '没有符合条件' in visit(c,'pub',ROOT+'?scope=update')
    assert DETAIL in visit(c,'pub',BASE+'/'+UID)
    for path in (DETAIL,CONFIRM):
        html=visit(c,'pub',path)
        for value in ('人工核验正文','独立意见甲','独立意见乙','作者，论文第 2 页'):
            assert value in html
        assert '<script>alert(1)' not in html
    data=approval(c)
    send(c,'pub',dict(data,csrf='wrong'),403)
    send(c,'pub',dict(data,confirm=''),422)
    send(c,'pub',dict(data,reason=' '),422)
    send(c,'pub',dict(data,draft='2'),409)
    send(c,'pub',dict(data,seal='changed'),409)
    send(c,'both',data,409)
    send(c,'pub',dict(data,action='return'),422)
    send(c,'pub',dict(data,action='publish'),422,DETAIL+'/return')
    send(c,'pub',{k:v for k,v in data.items() if k not in ('seal','confirm')},422,BASE+'/'+UID)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==0
    receipt=send(c,'pub',data)
    assert send(c,'pub',data)==receipt
    assert '已批准入库' in visit(c,'pub',receipt)
    assert '已批准入库' not in visit(c,'both',receipt)
    assert '暂时没有待发布' in visit(c,'pub',ROOT)
    assert '已入库' in visit(c,'owner',BASE+'/'+UID)
    member=visit(c,'reader','/problems/'+UID)
    assert '人工核验正文' in member and '独立意见' not in member and data['reason'] not in member
    assert '新版名称' in visit(c,'reader','/search?q=新版名称')
    send(c,'pub',dict(data,reason='改写已经发布的依据'),409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==1
        assert db.execute("SELECT count(*) FROM expert_events WHERE action='publish'").fetchone()[0]==1
        assert db.execute('PRAGMA foreign_key_check').fetchone() is None


def test_return_is_version_bound_and_reopens_only_for_owner(desk):
    c,folder=desk
    ready(c)
    pending=approval(c)
    data=rejection()
    send(c,'pub',dict(data,reason=''),422,DETAIL+'/return')
    send(c,'pub',dict(data,draft='3'),409,DETAIL+'/return')
    back=send(c,'pub',data,path=DETAIL+'/return')
    assert back==send(c,'pub',data,path=DETAIL+'/return')
    assert '已退回主审修订' in visit(c,'pub',back)
    assert data['reason'] in visit(c,'owner',BASE+'/'+UID)
    assert 'data-review-form' not in visit(c,'first',BASE+'/'+UID)
    assert pending['reason'] in send(c,'pub',pending,409)
    submit(c,rev=6)
    post(c,'first',UID,'agree',7)
    post(c,'second',UID,'agree',8)
    visit(c,'pub',DETAIL+'?revision=5&draft=1',409)
    assert '修订 2' in visit(c,'pub',DETAIL)
    send(c,'pub',dict(pending,revision='9',draft='2'),409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM expert_votes').fetchone()[0]==4


@pytest.mark.parametrize('who',['both','first'])
def test_conflicted_or_revoked_cannot_approve(desk,who):
    c,folder=desk
    post(c,'owner',UID,'claim',1)
    submit(c)
    post(c,who,UID,'agree',3)
    post(c,'second',UID,'agree',4)
    if who=='both':
        assert '共 1 道题' in visit(c,who,ROOT+'?scope=conflict')
        assert '分别由不同账号担任' in visit(c,who,DETAIL)
        visit(c,who,CONFIRM,409)
        send(c,who,approval(c),409)
    else:
        data=approval(c)
        with closing(connect(folder/'index.sqlite')) as db,db:
            db.execute("UPDATE users SET roles='[]' WHERE handle='first'")
        send(c,'pub',data,409)
        assert '已无审校权限' in visit(c,'pub',DETAIL)
        assert 'pub-confirm' not in visit(c,'pub',CONFIRM,409)
        send(c,'pub',rejection(),path=DETAIL+'/return')


def test_changed_opinion_during_formula_check_requires_fresh_confirmation(desk,monkeypatch):
    from site_app import problem_editorial_latex
    c,folder=desk
    ready(c)
    data=approval(c)
    def modify(items):
        with closing(connect(folder/'index.sqlite')) as db,db:
            db.execute("UPDATE expert_votes SET reason='不同的核对意见' WHERE actor='second'")
        return {key:{'warning':0,'fallbacks':0} for key,_,_ in items}
    monkeypatch.setattr(problem_editorial_latex,'render_many',modify)
    send(c,'pub',data,409)
    assert '不同的核对意见' in visit(c,'pub',DETAIL)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==0
