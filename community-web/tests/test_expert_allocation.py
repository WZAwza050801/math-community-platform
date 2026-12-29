from contextlib import closing
from html import unescape
import re
import secrets

from site_app.db import connect
from site_app.expert_allocation import ROOT, directions, plan
from test_expert_review import desk, visit, post
from test_trial_catalog_reading import reading


def test_matching_and_balance():
    assert directions('["数论","MSC 53D42","组合数学","未知方向",null]')==['discrete','geometry','number-theory']
    people=[dict(handle=h,current=n) for h,n in [('x',10),('y',0),('z',0)]]
    tasks=[(str(i),1,{'analysis'}) for i in range(1090)]
    choices={p['handle']:['analysis'] for p in people}
    rows,added=plan(people,tasks,choices,0)
    assert len(set(r[0] for r in rows))==sum(added.values())==1090
    assert sorted(p['current']+added[p['handle']] for p in people)==[366,367,367]
    assert plan(people,list(reversed(tasks)),choices,0)==(rows,added)


def test_scarce_first_and_fallback():
    people=[dict(handle=h,current=0) for h in 'xyz']
    tasks=[('a',1,{'geometry','analysis'}),('b',1,{'analysis'}),('c',1,set()),('d',1,set())]
    choices={'x':['analysis'],'y':['geometry'],'z':['fallback']}
    rows,added=plan(people,tasks,choices,1)
    assert [(uid,h) for uid,_,h,_ in rows]==[('b','x'),('a','y'),('c','z'),('d',None)]
    assert sum(added.values())==3
    assert not plan(people,tasks,{'x':['discrete']},0)[1]


def send(c,data,status=200,who='pub'):
    r=c.post(ROOT,data={'csrf':who,**data},headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status,(r.status_code,re.findall('role="alert">([^<]+)',r.text))
    assert 'no-store' in r.headers['cache-control']
    return r.headers['location'] if status==303 else r.text


def preview(c):
    form={'step':'preview','intent':secrets.token_hex(16),'area.geometry.first':'yes','area.fallback.first':'yes','limit':'2'}
    html=send(c,form)
    assert '确认分配 2 题' in html
    html=html.split('<div class="alloc">')[1].split('</form>')[0]
    return dict({k:unescape(v) for k,v in re.findall('type="hidden" name="([^"]+)" value="([^"]*)"',html)},confirm='yes')


def test_confirm_replay_and_audit(desk):
    c,folder=desk
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET research_areas='[\"几何\"]' WHERE handle='first'")
    assert 'name="area.geometry.first" value="yes" checked' in visit(c,'pub',ROOT)
    assert ROOT in visit(c,'pub','/staff/reviewer-workload')
    post(c,'owner','a','claim',1)
    form=preview(c)
    send(c,dict(form,limit='1'),409)
    send(c,dict(form,confirm=''),422)
    result=send(c,form,303)
    assert send(c,form,303)==result
    assert '已分配 2 题给 1 位审校员' in visit(c,'pub',result)
    assert '已分配 2 题给' not in visit(c,'both',result)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT owner FROM expert_tasks WHERE uid='a'").fetchone()[0]=='owner'
        assert db.execute("SELECT count(*) FROM expert_tasks WHERE owner='first'").fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM campus_audit_log WHERE action='assign' AND related='first'").fetchone()[0]==2


def test_stale_role_and_tamper(desk):
    c,folder=desk
    for who in ('owner','other','reader'):
        visit(c,who,ROOT,404)
        send(c,{},404,who)
    form=preview(c)
    send(c,dict(form,csrf='wrong'),403)
    send(c,dict(form,**{'area.geometry.second':'yes'}),409)
    post(c,'owner','a','claim',1)
    send(c,form,409)
    form=preview(c)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='first'")
    send(c,form,409)
    with closing(connect(folder/'index.sqlite')) as db:
        assert not db.execute("SELECT 1 FROM expert_events WHERE action='assign'").fetchone()
