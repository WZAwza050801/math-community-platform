"""The member reports the exact text being read. An accepted report never admits an AI draft."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import re
import secrets
from threading import Barrier

from site_app.db import connect
from test_expert_review import desk, post, ready, visit, BASE
from test_trial_catalog_reading import reading


QUEUE = '/staff/problem-corrections'
MINE = '/account/problem-corrections'


def report_fields(c, page):
    html = visit(c, 'reader', page)
    section = re.search(r'<form class="pc-fields".*?</form>', html, re.S)[0]
    data = dict(re.findall('type="hidden" name="([^"]+)" value="([^"]+)"',section))
    data.update(location='第 3 行', body='不公开 <script>1</script>',source='书第 7 页')
    return data


def send(c, who, path, data, status=303):
    r=c.post(path, headers={'cookie':'session='+who}, data=data, follow_redirects=False)
    assert r.status_code==status, (path, r.status_code, r.text[:120])
    return r.headers.get('location')


def action(name, revision, who='owner', **fields):
    return dict(csrf=who, intent=secrets.token_hex(16), action=name, revision=str(revision),
                reason='内部依据', reply='已复核量词', **fields)


def test_inline_report_review_and_verified_resolution(desk):
    c, folder = desk
    form = report_fields(c,'/audit-problems/added-id')
    assert form['snapshot']==c.app.state.expert_snapshot and 'version' not in form
    path = '/problems/added-id/correction'
    send(c,'reader',path,{**form,'csrf':'bad'},403)
    send(c,'reader',path,{**form,'snapshot':'stale'},409)
    send(c,'reader','/problems/missing/correction',form,404)
    receipt = send(c,'reader',path,form)
    assert receipt==send(c,'reader',path,form)
    send(c,'reader',path,{**form,'body':'修改'},409)
    key = receipt.rsplit('/',1)[1]
    review = QUEUE+'/'+key
    assert key.startswith('dc-') and key in visit(c,'reader',MINE+'?scope=draft')
    assert key not in visit(c,'reader',MINE+'?scope=main')
    assert '&lt;script&gt;' in visit(c,'reader',receipt)
    assert key in visit(c,'owner',QUEUE+'?state=received&q=added-id')
    assert key not in visit(c,'owner',QUEUE+'?q=not-found')
    assert key not in visit(c,'pub',QUEUE+'?state=')
    assert review not in visit(c,'other',QUEUE)
    for actor in ('owner','other','pub'):
        visit(c,actor,receipt,404)
    for actor in ('reader','other','pub'):
        visit(c,actor,review,404)
        send(c,actor,review,action('accept',1,actor),404)
    send(c,'owner',review,action('propose',1),409)
    send(c,'owner',review,action('take',1))
    assert '审校中' in visit(c,'reader',receipt)
    approve = action('accept',2)
    send(c,'owner',review,approve)
    send(c,'owner',review,approve)
    send(c,'owner',review,action('reject',2),409)
    result = visit(c,'reader',receipt)
    assert '已采纳' in result and '已复核量词' in result and '内部依据' not in result
    assert review in visit(c,'first',BASE+'/added-id')
    assert review not in visit(c,'pub',BASE+'/added-id')
    visit(c,'reader','/problems/added-id',404)
    send(c,'owner',review,action('confirm',3,base='1'),409)
    assert '查看试读稿纠错结果' in visit(c,'reader','/account/notifications')
    with closing(connect(folder/'index.sqlite')) as db:
        assert db.execute("SELECT count(*) FROM trial_releases").fetchone()[0]==2
        assert db.execute("SELECT count(*) FROM expert_admissions").fetchone()[0]==0
        notifications = db.execute("SELECT id FROM notifications WHERE user_id='reader'").fetchall()
        assert len(notifications)==1
    assert send(c,'reader','/account/notifications/'+notifications[0][0]+'/read',{'csrf':'reader'})==receipt
    ready(c)
    post(c,'pub','added-id','publish',5)
    send(c,'owner',review,action('confirm',3,base='0'),409)
    send(c,'owner',review,action('confirm',3,base='1'))
    assert '查看更正版' in visit(c,'reader',receipt)


def test_candidate_race_and_main_report_isolation(desk):
    c,folder = desk
    form=report_fields(c,'/audit-problems/candidate-a')
    receipt=send(c,'reader','/problems/candidate-a/correction',form)
    key=receipt.rsplit('/',1)[1]
    review=QUEUE+'/'+key
    gate=Barrier(2)
    def race(actor):
        gate.wait(timeout=8)
        return c.post(review, headers={'cookie':'session='+actor},
                      data=action('reject',1,actor),follow_redirects=False).status_code
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(race,['first','second']))==[303,409]
    assert '未采纳' in visit(c,'reader',receipt)
    assert key in visit(c,'owner',QUEUE+'?state=rejected&q='+key[:8])
    assert key not in visit(c,'owner',QUEUE)
    main=report_fields(c,'/problems/a?edition=original')
    assert 'snapshot' not in main and 'version' in main
    receipt2=send(c,'reader','/problems/a/correction',main)
    assert '/pc-' in receipt2 and receipt2 in visit(c,'reader',MINE+'?scope=main')
    send(c,'owner',QUEUE+'/'+receipt2.rsplit('/',1)[1],action('accept',1),409)
    with closing(connect(folder/'index.sqlite')) as db,db:
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id='reader'").fetchone()[0]==1
        db.execute("UPDATE users SET roles='[]' WHERE handle='owner'")
    visit(c,'owner',review,404)
    send(c,'owner',review,action('accept',2),404)


def test_paging_export_and_account_closure(desk):
    from site_app.account_export import build_export
    from site_app.db import hash_password
    from site_app.writes import _close_account, CLOSURE_CONFIRMATION

    c,folder=desk
    form=report_fields(c,'/audit-problems/added-id')
    receipt=send(c,'reader','/problems/added-id/correction',form)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.executemany("""INSERT INTO reading_corrections
            (id,user_id,uid,snapshot,draft_title,location,body,source,state,created_at)
            VALUES (?,'reader','added-id',?,'title','段落','说明','','received',strftime('%Y-%m-%dT%H:%M:%SZ','now'))""",
            [('dc-'+str(i).zfill(24),form['snapshot']) for i in range(51)])
    send(c,'reader','/problems/added-id/correction',{**form,'intent':secrets.token_hex(16)},429)
    assert '下一页' in visit(c,'owner',QUEUE+'?q=added-id')
    assert '上一页' in visit(c,'reader',MINE+'?offset=50')
    assert '共 52 条纠错' in visit(c,'owner',QUEUE+'?scope=draft')
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET password_hash=? WHERE handle='reader'",(hash_password('test-only','reader'),))
        actor=db.execute("SELECT * FROM users WHERE handle='reader'").fetchone()
        rows=build_export(db,actor)['scope']['problem_corrections']
        assert len(rows)==52 and any(r['body']==form['body'] for r in rows)
        _close_account(db,dict(email=actor['email'],password='test-only',intentId=secrets.token_hex(16),
                               confirmation=CLOSURE_CONFIRMATION),actor)
        assert not db.execute("SELECT 1 FROM reading_corrections WHERE user_id IS NOT NULL OR body<>'' OR state<>'withdrawn'").fetchone()
        assert not db.execute('PRAGMA foreign_key_check').fetchone()
    visit(c,'owner',QUEUE+'/'+receipt.rsplit('/',1)[1],404)
