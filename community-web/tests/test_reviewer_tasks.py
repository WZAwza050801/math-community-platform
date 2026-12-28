"""The reviewer inbox follows assignments, not URL-supplied handles or stale sessions."""
from contextlib import closing

from site_app.db import connect
from test_trial_catalog_reading import reading
from test_expert_review import BASE, CHECKS, desk, post, visit

TASKS = '/staff/review-tasks'


def test_personal_inbox_is_bound_to_verified_editor(desk):
    c,folder = desk
    for role in ('other','pub','reader'):
        visit(c,role,TASKS,404)
    assert '还没有分配给你的题目' in visit(c,'owner',TASKS)
    post(c,'pub','added-id','assign',1,target='owner',reason='核实出处及定理编号')
    post(c,'first','a','claim',1)
    inbox = visit(c,'owner',TASKS+'?owner=first&mine=review&page=999999')
    assert '核实出处及定理编号' in inbox and '共 1 道题' in inbox
    assert BASE+'/added-id?mine=1' in inbox and BASE+'/a?' not in inbox
    assert '核实出处及定理编号' not in visit(c,'first',TASKS+'?owner=owner')
    assert '没有符合条件' in visit(c,'owner',TASKS+'?q=absent')
    assert '共 1 道题' in visit(c,'owner',TASKS+'?state=editing&q=added-id')
    assert 'data-review-form' not in visit(c,'first',BASE+'/added-id')
    post(c,'pub','added-id','assign',2,target='first',reason='请接续')
    assert '还没有分配给你的题目' in visit(c,'owner',TASKS)
    assert '共 2 道题' in visit(c,'first',TASKS)
    with closing(connect(folder/'index.sqlite')) as db, db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='first'")
    visit(c,'first',TASKS,404)


def test_edit_save_send_return_and_resubmit_inbox(desk):
    c,_ = desk
    uid = 'added-id'
    post(c,'pub',uid,'assign',1,target='owner',reason='请核对条件')
    post(c,'owner','a','claim',1)
    detail = BASE+'/'+uid
    url = uid+'?mine=1&state=editing&q=added-id'
    html = visit(c,'owner',BASE+'/'+url)
    assert 'data-review-form' in html and '请核对条件' in html
    fields = dict(title='修订后专属标题',markdown='稿件 $x$ <script>bad()</script>',base='0',source='文献第 3 页')
    saved = post(c,'owner',url,'save',2,reason='核查了相关定理',**fields)
    assert saved.headers['location']==detail+'?state=editing&q=added-id&mine=1'
    draft = visit(c,'owner',saved.headers['location'])
    assert '已保存草稿' in draft and '核查了相关定理</textarea>' in draft
    assert '<script>bad()' not in draft and TASKS+'?state=editing&amp;q=added-id' in draft
    assert '共 1 道题' in visit(c,'owner',TASKS+'?q=修订后专属标题')
    assert '修订后专属标题' not in visit(c,'second',TASKS)
    post(c,'first',uid,'save',3,409,**fields)
    post(c,'owner',uid,'submit',3,422,**fields)
    post(c,'owner',uid,'submit',3,**CHECKS,**fields)
    sent = visit(c,'owner',detail)
    assert '已提交复核' in sent and 'data-review-form' not in sent
    assert '共 1 道题' in visit(c,'owner',TASKS+'?state=review')
    post(c,'first',uid,'return',4,reason='补全边界条件')
    inbox = visit(c,'owner',TASKS)
    assert inbox.index('补全边界条件') < inbox.index(BASE+'/a?')
    post(c,'owner',uid,'save',5,**fields)
    html = visit(c,'owner',detail)
    assert '退回意见' in html and '补全边界条件' in html and '分配说明' in html
    post(c,'owner',uid,'submit',6,**fields,**CHECKS)
    assert '退回意见 ·' not in visit(c,'owner',detail)
    post(c,'first',uid,'agree',7)
    assert '1 / 2 人通过' in visit(c,'owner',TASKS)
    post(c,'second',uid,'agree',8)
    assert '共 1 道题' in visit(c,'owner',TASKS+'?state=ready')
    assert 'data-review-form' not in visit(c,'owner',detail)
