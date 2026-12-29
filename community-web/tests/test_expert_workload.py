"""Synthetic assignment cycles, workload and hand-confirmed inbox reminders."""
from contextlib import closing
from html import unescape
import re
import secrets

import pytest

from site_app import expert_workload
from site_app.db import connect
from test_expert_review import BASE, desk, post, submit, visit
from test_trial_catalog_reading import reading


ROOT = '/staff/reviewer-workload'
TASKS = '/staff/review-tasks'
UID = 'added-id'
OLD = '2026-03-31'
TODAY = '2026-04-01'


@pytest.fixture
def scheduled(desk,monkeypatch):
    monkeypatch.setattr(expert_workload,'today',lambda:TODAY)
    c,_=desk
    post(c,'pub',UID,'assign',1,target='owner')
    return desk


def send(c,data,commit=False,status=200,who='pub'):
    path=ROOT+('/apply' if commit else '/preview')
    r=c.post(path,data={'csrf':who,**data},headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status,(status,r.status_code,re.findall(r'role="alert">.{0,40}[^<]*</h1><p>([^<]+)',r.text,re.S))
    assert 'no-store' in r.headers['cache-control']
    return r.headers['location'] if status==303 else r.text


def selection(c,action='deadline',due=OLD,uids=(UID,)):
    html=visit(c,'pub',ROOT)
    data=dict(intent=secrets.token_hex(16),action=action,due=due)
    for uid in uids:
        data['pick.'+uid]=re.search('name="pick[.]'+uid+'" value="([^"]+)"',html)[1]
    return data


def preview(c,*args,**kw):
    return confirmation_fields(send(c,selection(c,*args,**kw)))


def confirmation_fields(html):
    html=html.split('class="wl-commit"',1)[1].split('</form>')[0]
    fields={k:unescape(v) for k,v in re.findall('type="hidden" name="([^"]+)" value="([^"]*)"',html)}
    return dict(fields,confirm='yes')


def apply(c,*args,**kw):
    return send(c,preview(c,*args,**kw),True,303)


def test_workload_roles_and_validation(scheduled):
    c,folder=scheduled
    for who in ('reader','owner','first'):
        visit(c,who,ROOT,404)
        send(c,{},False,404,who)
    page=visit(c,'other',ROOT)
    assert '只读视图' in page and '@first' in page and '@owner' in page
    assert 'wl-actions' not in page and ROOT in visit(c,'other','/staff/workbench')
    data=selection(c)
    send(c,data,False,404,'other')
    send(c,dict(data,csrf='bad'),False,403)
    send(c,dict(data,due='2026-02-31'),False,422)
    send(c,dict(data,action='remind'),False,409)
    send(c,dict(data,action='clear_due'),False,409)
    send(c,dict(data,**{'pick.a':'invalid'}),False,409)
    saved=preview(c)
    send(c,dict(saved,confirm=''),True,422)
    send(c,dict(saved,due=TODAY),True,409)
    send(c,dict(saved,action='remind'),True,409)
    send(c,dict(saved,csrf='both'),True,409,'both')
    with closing(connect(folder/'index.sqlite')) as db,db:
        assert not db.execute('SELECT 1 FROM expert_schedule_events').fetchone()
        db.execute("""UPDATE users SET roles='["role_admin"]' WHERE handle='other'""")
    assert '只读视图' in visit(c,'other',ROOT)
    send(c,dict(saved,csrf='other'),True,404,'other')


def test_beijing_dates_calendar_and_personal_filter(scheduled,monkeypatch):
    c,folder=scheduled
    apply(c,due=TODAY)
    assert '今天截止' in visit(c,'owner',TASKS)
    assert '没有逾期任务' in visit(c,'owner',TASKS+'?late=1')
    send(c,selection(c,'remind'),False,409)
    monkeypatch.setattr(expert_workload,'today',lambda:'2026-04-02')
    assert UID in visit(c,'owner',TASKS+'?late=1')
    assert '已逾期' in visit(c,'owner',BASE+'/'+UID)
    assert UID in visit(c,'pub',ROOT+'?owner=@owner&status=late')
    assert UID not in visit(c,'pub',ROOT+'?owner=second&status=late')
    old=preview(c,'remind')
    apply(c,due='2026-04-20')
    send(c,old,True,409)
    assert UID in visit(c,'pub',ROOT+'?status=future')
    apply(c,'clear_due')
    assert '未设截止日期' in visit(c,'owner',BASE+'/'+UID)
    with closing(connect(folder/'index.sqlite')) as db:
        assert not db.execute("SELECT 1 FROM notifications WHERE event_key LIKE 'expert-due:%'").fetchone()


def test_group_delivery_once_daily_and_inbox_link(scheduled,monkeypatch):
    c,folder=scheduled
    post(c,'owner','a','claim',1)
    post(c,'first','b','claim',1)
    uids=(UID,'a','b')
    apply(c,uids=uids)
    data=preview(c,'remind',uids=uids)
    concurrent=preview(c,'remind',uids=uids)
    result=send(c,data,True,303)
    assert result==send(c,data,True,303)
    assert '已向 2 位主审发送站内提醒，涉及 3 道题' in visit(c,'pub',result)
    assert '已向 2 位主审' not in visit(c,'both',result)
    send(c,concurrent,True,409)
    send(c,selection(c,'remind'),False,409)
    assert '今天已提醒' in visit(c,'pub',ROOT)
    page=visit(c,'owner','/account/notifications?kind=system')
    assert '有 2 道审校任务已逾期' in page and '查看逾期任务' in page
    assert '有 1 道审校任务已逾期' in visit(c,'first','/account/notifications')
    assert '审校任务已逾期' not in visit(c,'reader','/account/notifications')
    with closing(connect(folder/'index.sqlite')) as db:
        rows=db.execute("SELECT user_id,id FROM notifications WHERE event_key LIKE 'expert-due:%'").fetchall()
        assert len(rows)==2
        assert db.execute("SELECT count(*) FROM campus_audit_log WHERE action='remind' AND role='archive_publisher'").fetchone()[0]==3
        notice=dict(rows)['owner']
    r=c.post('/account/notifications/'+notice+'/read',data={'csrf':'owner'},
             headers={'cookie':'session=owner'},follow_redirects=False)
    assert r.status_code==303 and r.headers['location']==TASKS+'?late=1'
    monkeypatch.setattr(expert_workload,'today',lambda:'2026-04-02')
    apply(c,'remind')


def test_save_keeps_deadline_submission_and_return_start_fresh_cycle(scheduled):
    c,_=scheduled
    apply(c)
    post(c,'owner',UID,'save',2,base='0',title='测试保存',markdown='保存草稿',source='来源')
    assert UID in visit(c,'owner',TASKS+'?late=1')
    assert '测试保存' not in visit(c,'other',ROOT)
    data=preview(c,'remind')
    submit(c,rev=3)
    send(c,data,True,409)
    assert '没有逾期任务' in visit(c,'owner',TASKS+'?late=1')
    post(c,'first',UID,'return',4)
    assert UID in visit(c,'pub',ROOT+'?status=unset')
    apply(c)
    old=preview(c,'remind')
    post(c,'owner',UID,'release',5)
    post(c,'second',UID,'claim',6)
    send(c,old,True,409)
    assert UID in visit(c,'pub',ROOT+'?owner=second&status=unset')


def test_stale_or_revoked_batch_never_partially_sends(scheduled):
    c,folder=scheduled
    post(c,'first','a','claim',1)
    apply(c,uids=(UID,'a'))
    data=preview(c,'remind',uids=(UID,'a'))
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='owner'")
    send(c,data,True,409)
    with closing(connect(folder/'index.sqlite')) as db,db:
        assert not db.execute("SELECT 1 FROM notifications WHERE event_key LIKE 'expert-due:%'").fetchone()
        assert not db.execute("SELECT 1 FROM expert_schedule_events WHERE action='remind'").fetchone()
        db.execute("UPDATE users SET roles='[]' WHERE handle='pub'")
    send(c,data,True,404)


def transfer(c,uids=(UID,),target='second'):
    return dict(selection(c,'transfer','',uids),target=target,reason='调整工作量 & 补充文献')


def test_transfer_load_preview_replay_and_deadline_reset(scheduled):
    c,folder=scheduled
    post(c,'first','a','claim',1)
    post(c,'second','b','claim',1)
    apply(c,uids=(UID,'a'))
    stale=preview(c,'remind')
    data=transfer(c,(UID,'a'))
    page=send(c,data)
    assert '@second' in page and '1 → 3' in page and page.count('1 → 0')==2
    assert '原截止日 '+OLD in page and '原主审' in page
    assert UID in visit(c,'owner',TASKS+'?late=1')
    confirm=confirmation_fields(page)
    location=send(c,confirm,True,303)
    assert send(c,confirm,True,303)==location
    assert '已将 2 道题转交给 @second' in visit(c,'pub',location)
    assert '已将 2 道题转交给' not in visit(c,'both',location)
    send(c,stale,True,409)
    assert UID not in visit(c,'owner',TASKS)
    assert UID in visit(c,'second',TASKS)
    assert '没有逾期任务' in visit(c,'second',TASKS+'?late=1')
    assert UID in visit(c,'pub',ROOT+'?status=unset&owner=second')
    assert '调整工作量 &amp; 补充文献' in visit(c,'second',BASE+'/'+UID)
    with closing(connect(folder/'index.sqlite')) as db:
        events=db.execute("SELECT uid,actor,target,reason FROM expert_events WHERE intent LIKE 'transfer-%'").fetchall()
        assert len(events)==2 and all(e['target']=='second' and e['actor']=='pub' for e in events)
        assert db.execute("""SELECT count(*) FROM campus_audit_log WHERE area='expert' AND action='assign'
                          AND related='second' AND role='archive_publisher'""").fetchone()[0]==2
    back=confirmation_fields(send(c,transfer(c,target='owner')))
    send(c,back,True,303)
    assert UID in visit(c,'pub',ROOT+'?status=unset&owner=owner')


def test_transfer_rejects_ineligible_tamper_and_stale_workload(scheduled):
    c,folder=scheduled
    data=transfer(c)
    for who in ('reader','owner','other'):
        send(c,data,False,404,who)
    for target in ('reader','pub','nobody',''):
        send(c,dict(data,target=target),False,422)
    send(c,dict(data,target='owner'),False,409)
    send(c,dict(data,reason=' '),False,422)
    send(c,dict(data,csrf='invalid'),False,403)
    send(c,dict(data,**{'pick.'+str(n):'x' for n in range(25)}),False,422)
    old=confirmation_fields(send(c,data))
    send(c,dict(old,confirm=''),True,422)
    for k,v in [('reason','另一项操作'),('target','first'),('forecast','fake'),('pick.'+UID,'0')]:
        send(c,{**old,k:v},True,409)
    post(c,'second','a','claim',1)
    send(c,old,True,409)
    new=confirmation_fields(send(c,data))
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET email_verified=0 WHERE handle='second'")
    send(c,new,True,409)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='pub'")
    send(c,new,True,404)
    assert UID in visit(c,'owner',TASKS)


def test_transfer_returned_draft_preserves_history_requires_new_review(scheduled):
    c,folder=scheduled
    submit(c)
    post(c,'first',UID,'agree',3)
    post(c,'pub',UID,'return',4,reason='需要修改定义')
    apply(c)
    send(c,confirmation_fields(send(c,transfer(c))),True,303)
    detail=visit(c,'second',BASE+'/'+UID)
    assert '需要修改定义' in detail and '人工核验正文' in detail
    post(c,'owner',UID,'save',5,409)
    post(c,'owner',UID,'save',6,409)
    submit(c,who='second',rev=6)
    with closing(connect(folder/'index.sqlite')) as db:
        assert tuple(db.execute("SELECT owner,state,draft FROM expert_tasks WHERE uid=?",(UID,)).fetchone())==('second','review',2)
        assert [tuple(r) for r in db.execute("SELECT author,number FROM expert_drafts WHERE uid=? ORDER BY number",(UID,))]==[('owner',1),('second',2)]
        assert [r[0] for r in db.execute("SELECT number FROM expert_votes WHERE uid=?",(UID,))]==[1]


def test_transfer_conflict_aborts_whole_batch_and_recovers_revoked_owner(scheduled):
    c,folder=scheduled
    post(c,'first','a','claim',1)
    def batch():
        return confirmation_fields(send(c,transfer(c,('a',UID))))
    saved=batch()
    post(c,'owner',UID,'save',2,base='0',title='未送审标题',markdown='保留草稿',source='原稿')
    send(c,saved,True,409)
    old=batch()
    apply(c)
    send(c,old,True,409)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='owner'")
    fresh=batch()
    send(c,fresh,True,303)
    assert '保留草稿' in visit(c,'second',BASE+'/'+UID)
    assert '未送审标题' not in visit(c,'other',ROOT)
    assert '还没有分配给你的题目' in visit(c,'first',TASKS)


def test_transfer_write_failure_rolls_back_assignments_audit_and_receipt(scheduled,monkeypatch):
    c,folder=scheduled
    post(c,'first','a','claim',1)
    fields=confirmation_fields(send(c,transfer(c,('a',UID))))
    original=expert_workload.write_action
    def stop_second(db,request,uid,form):
        expert_workload.require(uid!=UID,'模拟第二题写入失败。')
        original(db,request,uid,form)
    monkeypatch.setattr(expert_workload,'write_action',stop_second)
    send(c,fields,True,409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT owner FROM expert_tasks WHERE uid='a'").fetchone()[0]=='first'
        assert not db.execute("SELECT 1 FROM expert_events WHERE intent LIKE 'transfer-%'").fetchone()
        assert not db.execute("SELECT 1 FROM campus_audit_log WHERE related='second'").fetchone()
        assert not db.execute("SELECT 1 FROM intents WHERE intent_id=?",(fields['intent'],)).fetchone()
    monkeypatch.setattr(expert_workload,'write_action',original)
    send(c,fields,True,303)


def test_transfer_conflicting_publishers_and_locked_drafts(scheduled):
    c,folder=scheduled
    post(c,'first','a','claim',1)
    post(c,'owner','b','claim',1)
    old=confirmation_fields(send(c,transfer(c,('a',UID))))
    submit(c)
    send(c,old,True,409)
    post(c,'first',UID,'agree',3)
    post(c,'second',UID,'agree',4)
    send(c,old,True,409)
    assert UID not in visit(c,'pub',ROOT)
    first=confirmation_fields(send(c,transfer(c,('a','b'))))
    other=confirmation_fields(send(c,transfer(c,('a','b'),'both'),who='both'))
    send(c,other,True,303,'both')
    send(c,first,True,409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert [r[0] for r in db.execute("SELECT owner FROM expert_tasks WHERE uid IN ('a','b')")]==['both','both']
        assert db.execute("SELECT count(*) FROM expert_events WHERE intent LIKE 'transfer-%'").fetchone()[0]==2
