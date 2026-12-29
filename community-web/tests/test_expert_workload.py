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
    html=send(c,selection(c,*args,**kw))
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
