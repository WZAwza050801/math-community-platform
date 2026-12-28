"""Two independent decisions on a temporary catalog. No staging writes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import secrets

from site_app.db import connect
from test_expert_review import BASE, desk, post, submit, visit
from test_trial_catalog_reading import reading


QUEUE = '/staff/peer-review'
PAIR = QUEUE+'/added-id'
OPINION = PAIR+'/opinion'


def form(**changes):
    data = dict(action='agree', reason='逐项核实原始出处及定义', confirm='yes',
                draft='1', revision='3', intent=secrets.token_hex(16))
    return {**data,**changes}


def decide(c,who,data,code=303,path=OPINION):
    r = c.post(path,data={'csrf':who,**data},headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==code,(r.status_code,r.text[:150])
    if code==303:
        assert 'no-store' in r.headers['cache-control']
        return r.headers['location']
    return r.text


def start(c):
    post(c,'owner','added-id','claim',1)
    submit(c)


def test_inline_diff_preserves_math_and_bounds_long_inputs():
    from site_app.peer_review import differences
    result=differences({'markdown':'$x>1$'},{'markdown':'$x>2$'})
    _,a,_,b=result['正文'][0]
    assert (True,'1') in a and (True,'2') in b
    assert ''.join(t for _,t in a)=='$x>1$'
    assert ''.join(t for _,t in b)=='$x>2$'
    assert differences({'markdown':'a\n'*950},{'markdown':'b\n'*950})['正文'][0][1]==[(False,'a\n'*950)]


def test_inbox_scoped_pair_and_opinion(desk):
    c,folder=desk
    start(c)
    for who in ('reader','pub','other'):
        for url in (QUEUE,PAIR,OPINION):
            visit(c,who,url,404)
        decide(c,who,form(),404)
    assert '暂时没有需要' in visit(c,'owner',QUEUE)
    visit(c,'owner',OPINION,409)
    decide(c,'owner',form(),409)
    assert '共 1 道题' in visit(c,'first',QUEUE+'?q=新版名称&stage=first&page=9999')
    assert '没有符合' in visit(c,'first',QUEUE+'?stage=second')
    assert '新版名称' not in visit(c,'first',QUEUE+'?q=not-found')
    pair=visit(c,'first',PAIR)
    assert '新问题' in pair and '新版名称' in pair and '作者，论文第 2 页' in pair
    assert '修改前 · 第 1 行' in pair and '填写复核意见' in pair
    assert 'name="reason"' in visit(c,'first',OPINION+'?draft=1&left=0')
    visit(c,'first',PAIR+'?left=1',404)
    visit(c,'first',PAIR+'?draft=2',409)
    decide(c,'first',form(csrf='x'),403)
    decide(c,'first',form(action='publish'),422)
    decide(c,'first',form(draft='4'),409)
    decide(c,'first',form(),409,OPINION+'?draft=7')
    assert '请填写复核' in decide(c,'first',form(reason='  '),422)
    invalid=decide(c,'first',form(confirm='',reason='<script>bad()</script>'),422)
    assert '&lt;script&gt;bad()' in invalid and '<script>bad()' not in invalid
    data=form(reason='独立意见 502')
    receipt=decide(c,'first',data,path=OPINION+'?stage=first&draft=1')
    assert receipt==decide(c,'first',data,path=OPINION+'?stage=first&draft=1')
    assert '独立意见 502' in visit(c,'first',receipt)
    assert '独立意见 502' not in visit(c,'second',receipt)
    assert '新版名称' not in visit(c,'first',QUEUE)
    assert '共 1 道题' in visit(c,'second',QUEUE+'?stage=second')
    assert '独立意见 502' not in visit(c,'second',OPINION)
    decide(c,'first',form(revision='4',action='return'),409)
    post(c,'first','added-id','return',4,409)
    decide(c,'first',dict(data,reason='重复使用'),409)
    failed=decide(c,'second',form(reason='旧意见请保留'),409)
    assert '旧意见请保留' in failed and 'class="pr-opinion' not in failed
    decide(c,'second',form(revision='4'))
    assert '暂时没有需要' in visit(c,'both',QUEUE)
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_votes').fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM expert_events WHERE action='agree'").fetchone()[0]==2
        assert db.execute("SELECT state FROM expert_tasks WHERE uid='added-id'").fetchone()[0]=='ready'
        assert db.execute('SELECT count(*) FROM expert_admissions').fetchone()[0]==0


def test_return_resubmission_compares_last_sent_instead_of_saved_copy(desk):
    c,_=desk
    start(c)
    result=decide(c,'first',form(action='return',reason='请补充分母非零条件'))
    assert '已退回修订' in visit(c,'first',result)
    assert '请补充分母非零条件' in visit(c,'owner',BASE+'/added-id')
    post(c,'owner','added-id','save',4,title='中间草稿',markdown='中间未送审',base='0')
    submit(c,rev=5,text='新条件 $x>0$ <script>bad()</script>')
    assert '共 1 道题' in visit(c,'first',QUEUE+'?stage=again')
    comparison=visit(c,'first',PAIR)
    assert 'value="1" selected' in comparison and '人工核验正文' in comparison
    assert '请补充分母非零条件' in comparison and '中间未送审' not in comparison
    assert '新条件' in comparison and '<script>bad()' not in comparison
    assert '中间未送审' in visit(c,'first',PAIR+'?left=2')
    visit(c,'first',OPINION+'?draft=1',409)
    decide(c,'first',form(revision='6',draft='1'),409)
    decide(c,'first',form(revision='6',draft='3'))


def test_concurrent_decisions_are_bound_to_task_revision(desk):
    c,folder=desk
    start(c)
    def vote(who):
        return c.post(OPINION,headers={'cookie':'session='+who},data=form(csrf=who),follow_redirects=False).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(vote,['first','second']))==[303,409]
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM expert_votes').fetchone()[0]==1


def test_moved_baseline_blocks_approval_and_revocation_blocks_return(desk):
    c,folder=desk
    post(c,'owner','a','claim',1)
    submit(c,uid='a',base=1)
    path=QUEUE+'/a/opinion'
    assert 'value="agree"' in visit(c,'first',path)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='second'")
        db.execute("""INSERT INTO trial_editions SELECT uid,2,1,title,markdown,source_sha,content_sha,
                      'owner',created_at FROM trial_editions WHERE uid='a' AND version=1""")
        db.execute("""INSERT INTO trial_approvals SELECT uid,version,content_sha,'both','重新核查',created_at
                      FROM trial_editions WHERE uid='a' AND version=2""")
        db.execute("UPDATE trial_releases SET version=2, review='reviewed' WHERE uid='a'")
    decide(c,'second',form(action='return'),404,path)
    stale=visit(c,'first',path)
    assert 'value="agree"' not in stale and '主库已更新' in stale
    decide(c,'first',form(),409,path)
    post(c,'first','a','agree',3,409)
    decide(c,'first',form(action='return'),303,path)
