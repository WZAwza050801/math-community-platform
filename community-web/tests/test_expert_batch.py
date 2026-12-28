"""Exercise the staff bank and batch decisions with a four-item disposable catalog."""
from contextlib import closing
import re
import secrets

from site_app.db import connect
from test_expert_review import BASE, desk, visit, post, submit
from test_trial_catalog_reading import reading


BANK = '/staff/question-bank'
PAIR = ('added-id','candidate-a')


def selection(who='pub',op='assign',revision=1,ids=PAIR):
    return {'action':op,'csrf':who,'intent':secrets.token_hex(16),
            'target':'owner' if op=='assign' else '',**{'pick.'+uid:str(revision) for uid in ids}}


def send(c,who,form,stage='preview',status=200):
    r=c.post(BASE+'/batch/'+stage,headers={'cookie':'session='+who},data=form,follow_redirects=False)
    assert r.status_code==status,(r.status_code,r.text[:200])
    assert 'no-store' in r.headers['cache-control']
    return r


def prepared(c,who='pub',**options):
    form=selection(who,**options)
    html=send(c,who,form).text
    assert '核对批量' in html
    if form['action']!='assign':
        assert '人工核验正文' in html and '作者，论文第 2 页' in html
        form.update({'checked.'+uid:'yes' for uid in PAIR})
    return dict(form,seal=re.search('name="seal" value="([a-f0-9]+)"',html)[1],
                confirm='yes',reason='本周独立核对的依据')


def draft_pair(c):
    for uid in PAIR:
        post(c,'owner',uid,'claim',1)
        submit(c,uid)


def test_directory_filters_and_read_only_staff(desk):
    c,folder=desk
    visit(c,'reader',BANK,404)
    html=visit(c,'other',BANK)
    assert '共 4 题' in html and '只读视图' in html and 'batch/preview' not in html
    assert '主库试读' in html and '仅试读稿' in html and '主库已发布' in html
    assert '共 2 题' in visit(c,'pub',BANK+'?release=snapshot')
    assert '共 1 题' in visit(c,'pub',BANK+'?kind=added&release=snapshot')
    assert '共 0 题' in visit(c,'owner',BANK+'?state=ready')
    post(c,'owner','added-id','claim',1)
    assert '共 1 题' in visit(c,'other',BANK+'?owner=%40OWNER&state=editing')
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("""UPDATE users SET roles='["role_admin"]' WHERE handle='other'""")
    assert '只读视图' in visit(c,'other',BANK)
    visit(c,'other',BASE,404)


def test_assign_preview_and_retry_record_once(desk):
    c,folder=desk
    form=prepared(c)
    assert '共 4 题' in visit(c,'pub',BANK+'?state=open')
    for _ in range(2):
        url=send(c,'pub',form,'apply',303).headers['location']
        assert '批量分配完成，共 2 道题' in visit(c,'pub',url)
        assert '批量分配完成' not in visit(c,'both',url)
    assert '共 2 题' in visit(c,'owner',BASE+'?mine=1')
    send(c,'pub',dict(form,reason='提交后改变依据'),'apply',409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT count(*) FROM expert_tasks WHERE state='editing' AND owner='owner'").fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM expert_events WHERE action='assign'").fetchone()[0]==2
        assert db.execute("""SELECT count(*) FROM campus_audit_log WHERE role='archive_publisher'
            AND actor='pub' AND action='assign' AND related='owner'""").fetchone()[0]==2
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==0


def test_unauthorized_empty_excess_and_tampering(desk):
    c,_=desk
    for who in ('reader','owner','other'):
        send(c,who,selection(who),status=404)
    send(c,'pub',selection('pub','agree'),status=404)
    send(c,'pub',selection('pub','publish'),status=422)
    send(c,'pub',selection(ids=[]),status=422)
    send(c,'pub',selection(ids=[str(i) for i in range(26)]),status=422)
    send(c,'pub',selection(ids=['not-a-question']),status=404)
    send(c,'pub',dict(selection(),csrf='incorrect'),status=403)
    send(c,'pub',dict(selection(),target='reader'),status=422)
    form=prepared(c)
    send(c,'pub',dict(form,confirm=''),'apply',422)
    send(c,'pub',dict(form,target='second'),'apply',409)
    send(c,'both',dict(form,csrf='both'),'apply',409)
    del form['pick.added-id']
    send(c,'pub',form,'apply',409)
    assert '共 4 题' in visit(c,'pub',BANK+'?state=open')


def test_no_partial_assignment_after_race_or_revocation(desk):
    c,folder=desk
    form=prepared(c)
    post(c,'first','candidate-a','claim',1)
    send(c,'pub',form,'apply',409)
    send(c,'pub',selection(ids=['candidate-a'],revision=2),status=409)
    single=prepared(c,ids=['added-id'])
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET email_verified=0 WHERE handle='owner'")
    send(c,'pub',single,'apply',422)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='pub'")
        assert db.execute("SELECT count(*) FROM expert_tasks WHERE owner='owner'").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM expert_events WHERE action='assign'").fetchone()[0]==0
    send(c,'pub',single,'apply',404)


def test_error_after_first_write_rolls_back_entire_batch(desk,monkeypatch):
    from site_app import expert_batch
    from site_app.errors import ApiError

    c,folder=desk
    form=prepared(c)
    write=expert_batch.write_action
    def interrupt(db,request,uid,single):
        if uid==PAIR[-1]:
            raise ApiError(409,'conflict','操作中断')
        write(db,request,uid,single)
        assert db.execute("SELECT count(*) FROM expert_events").fetchone()[0]==1
    monkeypatch.setattr(expert_batch,'write_action',interrupt)
    send(c,'pub',form,'apply',409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT count(*) FROM expert_events").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM expert_tasks WHERE state='open'").fetchone()[0]==4
        assert db.execute("SELECT count(*) FROM campus_audit_log WHERE area='expert'").fetchone()[0]==0


def test_two_independent_votes_then_individual_release(desk):
    c,_=desk
    draft_pair(c)
    send(c,'owner',selection('owner','agree',3),status=409)
    form=prepared(c,'first',op='agree',revision=3)
    send(c,'first',dict(form,**{'checked.candidate-a':'no'}),'apply',422)
    send(c,'first',form,'apply',303)
    send(c,'first',form,'apply',303)
    send(c,'first',selection('first','agree',4),status=409)
    send(c,'second',prepared(c,'second',op='agree',revision=4),'apply',303)
    assert '共 2 题' in visit(c,'pub',BANK+'?state=ready&release=snapshot')
    visit(c,'reader','/problems/added-id',404)
    post(c,'pub','added-id','publish',5)
    published=visit(c,'other',BANK+'?release=reviewed&state=released&q=新版名称')
    assert '共 1 题' in published and '主库已发布 · v1' in published and '本周独立' not in published
    assert '共 1 题' in visit(c,'pub',BANK+'?state=ready&release=snapshot')


def test_batch_return_keeps_drafts_and_unpublished_boundary(desk):
    c,folder=desk
    draft_pair(c)
    form=prepared(c,'pub',op='return',revision=3)
    send(c,'pub',form,'apply',303)
    assert '共 2 题' in visit(c,'owner',BANK+'?state=returned&mine=1')
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT count(*) FROM expert_drafts").fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM expert_votes").fetchone()[0]==0
        assert db.execute("SELECT count(*) FROM trial_releases").fetchone()[0]==2
