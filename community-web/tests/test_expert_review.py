"""Disposable full-catalog fixtures. No production account, email or snapshot."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import importlib
import json
import re
import secrets
from threading import Barrier

from fastapi.testclient import TestClient
import pytest

from site_app import campus_audit_reading as audit
from site_app.db import connect
from test_campus_audit_reading import make_data
from test_trial_catalog_reading import reading


BASE = '/staff/expert-review'
ROLES = {'owner':['archive_editor'], 'first':['archive_editor'], 'second':['archive_editor'],
         'pub':['archive_publisher'], 'other':['staff'], 'both':['archive_publisher','archive_editor']}
CHECKS = dict(source_ok='yes', meaning_ok='yes', teaching_ok='yes', status_ok='yes', rights_ok='yes')


@pytest.fixture
def desk(reading, monkeypatch):
    client, folder = reading
    path = folder / audit.SNAPSHOT
    make_data(client, path, monkeypatch)
    data = json.loads(path.read_text(encoding='utf8'))
    data.append(dict(data[0], uid='added-id', kind='added', title='新问题', grade='C', pending=['研究状态','定义']))
    path.write_text(json.dumps(data), encoding='utf8')
    monkeypatch.setattr(audit, 'SHA256', hashlib.sha256(path.read_bytes()).hexdigest())
    with closing(connect(folder/'index.sqlite')) as db, db:
        for name, roles in ROLES.items():
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified,roles)
                          VALUES(?,?,?,'x',?,1,?)""", (name,name,name+'@example.invalid',name,json.dumps(roles)))
            db.execute("INSERT INTO sessions VALUES(?,?,1,?,'2999-01-01T00:00:00Z')", (name,name,name))
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app,base_url='https://trial.example.invalid') as c:
        yield c, folder


def visit(c, who, path, status=200):
    r=c.get(path,headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status, (path,r.status_code,r.text[:150])
    assert 'no-store' in r.headers['cache-control']
    return r.text


def confirmation(c,who,uid):
    html=visit(c,who,'/staff/publication/'+uid+'/confirm')
    fields = {key:re.search('name="'+key+'" value="([^"]+)"',html)[1] for key in ('intent','draft','seal')}
    return dict(fields,confirm='yes')


def post(c,who,uid,action,revision,status=303,**kw):
    data=dict(csrf=who,action=action,revision=str(revision),reason='核对原文第 2 页与定义的依据',
              intent=secrets.token_hex(16))
    if action=='publish' and 'seal' not in kw:
        data.update(confirmation(c,who,uid))
    data.update(kw)
    r=c.post(BASE+'/'+uid,data=data,headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status, (action,status,r.status_code,r.text[:210])
    return r


def submit(c,uid='added-id',rev=2,base=0,who='owner',text='## 人工核验正文\n\n公式 $x^2$'):
    post(c,who,uid,'submit',rev,title='新版名称',markdown=text,base=str(base),source='作者，论文第 2 页',**CHECKS)


def ready(c,uid='added-id',**kwargs):
    post(c,'owner',uid,'claim',1)
    submit(c,uid,**kwargs)
    post(c,'first',uid,'agree',3)
    post(c,'second',uid,'agree',4)


def test_seed_filters_guard_and_idempotence(desk):
    c,folder=desk
    assert '共 4 题' in visit(c,'owner',BASE)
    assert '共 1 题' in visit(c,'pub',BASE+'?grade=E')
    assert '共 1 题' in visit(c,'first',BASE+'?issue=研究状态')
    assert '共 1 题' in visit(c,'first',BASE+'?q=added-id')
    visit(c,'reader',BASE,404)
    visit(c,'other',BASE+'/a',404)
    visit(c,'reader','/problems/added-id',404)
    assert '&lt;script&gt;' in visit(c,'owner',BASE+'/a')
    post(c,'reader','a','claim',1,404)
    post(c,'owner','a','claim',1,403,csrf='invalid')
    post(c,'owner','a','assign',1,404,target='first')
    post(c,'pub','a','assign',1,422,target='reader')
    post(c,'pub','a','assign',1,target='first',intent='same-assign-000001')
    post(c,'pub','a','assign',1,target='first',intent='same-assign-000001')
    post(c,'pub','a','assign',1,409,target='second',intent='same-assign-000001')
    post(c,'owner','a','claim',1,409)
    assert '共 1 题' in visit(c,'first',BASE+'?mine=1')
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_events').fetchone()[0]==1
        assert db.execute('SELECT count(*) FROM trial_releases').fetchone()[0]==2


def test_simultaneous_claim_has_one_winner(desk):
    c,_=desk
    gate=Barrier(2)
    def race(name):
        gate.wait(timeout=8)
        return c.post(BASE+'/a',data={'action':'claim','csrf':name,'revision':'1','intent':secrets.token_hex(16)},
                      headers={'cookie':'session='+name},follow_redirects=False).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(race,['owner','second']))==[303,409]


def test_revision_diff_return_and_votes_bound_to_exact_draft(desk):
    c,folder=desk
    uid='added-id'
    post(c,'owner',uid,'claim',1)
    post(c,'owner',uid,'submit',2,422,base='0',title='题',markdown='草稿',source='文献')
    post(c,'owner',uid,'save',2,base='0',title='题',markdown='旧草稿 <script>oops()</script>')
    submit(c,rev=3)
    detail=visit(c,'first',BASE+'/'+uid+'?left=1&right=2')
    assert '旧草稿' in detail and '人工核验正文' in detail and '<script>oops' not in detail
    assert '人工核验正文' not in visit(c,'reader',audit.PATH+uid)
    post(c,'owner',uid,'agree',4,409)
    post(c,'first',uid,'agree',4)
    post(c,'first',uid,'agree',5,409)
    post(c,'pub',uid,'publish',5,409,seal='')
    post(c,'second',uid,'return',5)
    submit(c,rev=6,text='重审后的正文')
    post(c,'first',uid,'agree',7)
    post(c,'pub',uid,'publish',8,409,seal='')
    post(c,'second',uid,'agree',8)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_votes').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM trial_releases').fetchone()[0]==2


@pytest.mark.parametrize('uid',['a','added-id','candidate-a'])
def test_release_visible_searchable_and_restarts(desk,uid):
    c,folder=desk
    with closing(connect(folder/'index.sqlite')) as db:
        before=db.execute('SELECT version FROM trial_releases WHERE uid=?',(uid,)).fetchone()
    ready(c,uid,base=before[0] if before else 0)
    confirmed=confirmation(c,'pub',uid)
    post(c,'pub',uid,'publish',5,**confirmed)
    post(c,'pub',uid,'publish',5,**confirmed)
    detail=visit(c,'reader','/problems/'+uid)
    assert '人工核验正文' in detail
    assert '作者，论文第 2 页' in detail
    assert '暂无来源记录。' not in detail
    assert '新版名称' in visit(c,'reader','/problems?q=新版名称&status=reviewed')
    assert '新版名称' in visit(c,'reader','/search?q=新版名称')
    assert '已入库' in visit(c,'reader',audit.PATH+uid)
    assert '已入库' in visit(c,'pub',BASE+'/'+uid)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM trial_releases').fetchone()[0]==(2 if before else 3)
        assert not db.execute('PRAGMA foreign_key_check').fetchone()
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==1
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app,base_url='https://trial.example.invalid') as restart:
        assert '人工核验正文' in visit(restart,'reader','/problems/'+uid)
        assert '共 4 题' in visit(restart,'first',BASE)


def test_separation_revocation_and_new_baseline(desk):
    c,folder=desk
    uid='added-id'
    post(c,'owner',uid,'claim',1)
    submit(c)
    post(c,'first',uid,'agree',3)
    post(c,'both',uid,'agree',4)
    post(c,'both',uid,'publish',5,409,seal='')
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='first'")
    post(c,'pub',uid,'publish',5,409,seal='')
    post(c,'pub',uid,'return',5)
    visit(c,'first',BASE,404)
    visit(c,'reader','/problems/added-id',404)


def test_failed_render_does_not_release(desk,monkeypatch):
    c,_=desk
    ready(c)
    from site_app import problem_editorial_latex
    monkeypatch.setattr(problem_editorial_latex,'render_many',lambda items: {key:{'warning':1,'fallbacks':0} for key,*_ in items})
    post(c,'pub','added-id','publish',5,422)
    visit(c,'reader','/problems/added-id',404)

def test_recheck_account_after_render_and_durable_reassignment(desk,monkeypatch):
    c,folder=desk
    ready(c)
    from site_app import problem_editorial_latex
    def revoke(items):
        with closing(connect(folder/'index.sqlite')) as db,db:
            db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='pub'")
        return {key:{'warning':0,'fallbacks':0} for key,*_ in items}
    monkeypatch.setattr(problem_editorial_latex,'render_many',revoke)
    post(c,'pub','added-id','publish',5,404)
    post(c,'both','added-id','assign',5,target='second')
    post(c,'both','added-id','publish',6,409,seal='')
    post(c,'owner','added-id','save',6,409,base='0',title='旧稿',markdown='越权')
    post(c,'second','added-id','release',6)
    post(c,'first','added-id','claim',7)
    assert '保存草稿' in visit(c,'first',BASE+'/added-id')
    visit(c,'reader','/problems/added-id',404)


def test_unsubmitted_text_preserved_and_stale_form_cannot_replace(desk):
    c,_=desk
    post(c,'owner','a','claim',1)
    r=post(c,'owner','a','submit',2,422,base='1',title='未送审新标题',markdown='需保留的编辑 <script>abc</script>')
    assert '需保留的编辑' in r.text and '<script>abc' not in r.text
    post(c,'owner','a','save',2,base='1',title='新标题',markdown='已保存稿件')
    r=post(c,'owner','a','save',2,409,base='1',title='旧标题',markdown='另一标签页写下的正文')
    assert '另一标签页写下的正文' in r.text
    assert '已保存稿件' in visit(c,'owner',BASE+'/a')
    assert '另一标签页写下的正文' not in visit(c,'first',BASE+'/a')


def test_extension_proof_is_required_at_restart(desk):
    c,folder=desk
    ready(c)
    post(c,'pub','added-id','publish',5)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("DELETE FROM expert_votes WHERE actor='first'")
    visit(c,'reader','/problems/added-id',404)
    from site_app.campus_trial_access import validate
    with pytest.raises(RuntimeError):
        validate(folder/'index.sqlite',folder/'editorial.sqlite',folder/'audit.sqlite',folder/'manifest.json',
                 full_catalog=True)
