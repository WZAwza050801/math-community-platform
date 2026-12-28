"""Counts and drill-downs in the private quality / review dashboard."""
from contextlib import closing
from html import unescape
import re
from urllib.parse import parse_qs, urlsplit

from site_app.db import connect
from test_expert_review import desk, post, ready, submit, visit
from test_trial_catalog_reading import reading


BOARD = '/staff/bank-progress'
BANK = '/staff/question-bank'
UID = 'added-id'


def links(html):
    return {unescape(url):int(n) for url,n in re.findall(r'href="(/staff/question-bank[^"]*)" data-count="([0-9]+)"',html)}


def drill(html, query):
    return links(html)[BANK+('?'+query if query else '')]


def test_roles_snapshot_and_no_private_data(desk):
    c,folder=desk
    visit(c,'reader',BOARD,404)
    for who in ('pub','both','owner','other'):
        page=visit(c,who,BOARD)
        assert '题库质量与审校进度' in page and 'method="post"' not in page.lower().split('class="bp">')[-1].split('</article>')[0]
        assert BOARD in visit(c,who,BANK)
        assert drill(page,'')==4 and drill(page,'state=open')==4
        assert drill(page,'metric=assigned')==0 and drill(page,'metric=first')==0
        assert drill(page,'release=pending')==2 and drill(page,'release=snapshot')==2
        assert drill(page,'grade=B&active=1')==2 and drill(page,'grade=E&active=1')==1
        assert '暂无主审' in page and '题目 &lt;script&gt;' not in page
    assert BOARD in visit(c,'other','/staff/workbench')
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("""UPDATE users SET roles='["role_admin"]' WHERE handle='other'""")
    assert 'role=role_admin' in visit(c,'other',BOARD)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("""UPDATE users SET roles='["news_editor"]' WHERE handle='other'""")
        db.execute("UPDATE users SET email_verified=0 WHERE handle='pub'")
    visit(c,'other',BOARD,404)
    visit(c,'pub',BOARD,403)


def test_resubmission_retains_history_without_old_votes(desk):
    c,_=desk
    post(c,'pub',UID,'assign',1,target='owner')
    assert drill(visit(c,'other',BOARD),'state=editing')==1
    submit(c)
    post(c,'first',UID,'agree',3)
    page=visit(c,'other',BOARD)
    assert drill(page,'metric=assigned')==drill(page,'metric=assign')==1
    assert drill(page,'metric=second')==1
    post(c,'second',UID,'return',4,reason='保密退回意见')
    returned=visit(c,'other',BOARD)
    assert drill(returned,'state=returned')==1 and drill(returned,'metric=second')==0
    submit(c,rev=5)
    page=visit(c,'other',BOARD)
    assert drill(page,'state=returned')==0 and drill(page,'metric=return')==1
    assert drill(page,'metric=first')==1 and drill(page,'metric=second')==0
    assert drill(page,'metric=submit')==1 and '提交复核</th><td>2</td>' in page
    assert '保密退回意见' not in page and '人工核验正文' not in page
    post(c,'first',UID,'agree',6)
    post(c,'second',UID,'agree',7)
    page=visit(c,'other',BOARD)
    assert drill(page,'state=ready')==1 and drill(page,'state=review')==0
    assert drill(page,'metric=agree')==1 and '复核通过票</th><td>3</td>' in page
    post(c,'pub',UID,'publish',8)
    page=visit(c,'pub',BOARD+'?kind=added')
    values=links(page)
    assert all(parse_qs(urlsplit(url).query).get('kind')==['added'] for url in values)
    assert values[BANK+'?kind=added&state=released']==values[BANK+'?kind=added&release=reviewed']==1
    assert drill(page,'kind=added&active=1')==0 and '暂无待核项' in page
    assert 'NaN' not in page and 'max="0"' not in page
    assert drill(visit(c,'other',BOARD),'release=reviewed')==1


def test_all_counts_match_queue_filters_and_unassigned_history(desk):
    c,_=desk
    ready(c)
    post(c,'owner','a','claim',1)
    post(c,'owner','a','release',2)
    post(c,'pub','b','assign',1,target='first')
    page=visit(c,'other',BOARD)
    assert drill(page,'metric=assigned')==2 and drill(page,'metric=claim')==2
    assert drill(page,'owner=first&state=editing')==1 and drill(page,'owner=owner&state=ready')==1
    assert drill(visit(c,'other',BOARD+'?kind=unknown'),'')==4
    for suffix in ('','?kind=existing'):
        items=links(visit(c,'other',BOARD+suffix))
        assert len(items)>=29
        for url,n in items.items():
            html=visit(c,'other',url)
            assert f'共 {n} 题</b>' in html,(url,n)
            if 'metric=' in url:
                assert 'name="metric"' in html
    assert '共 4 题</b>' in visit(c,'other',BANK+'?metric=unknown')


def test_corrected_reader_version_not_counted_as_expert_completion(desk):
    c,folder=desk
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("""INSERT INTO trial_approvals SELECT uid,version,content_sha,'first','核实纠错',created_at
                      FROM trial_editions WHERE uid='a'""")
        db.execute("UPDATE trial_releases SET review='reviewed' WHERE uid='a'")
    page=visit(c,'other',BOARD)
    assert drill(page,'release=reviewed')==1 and drill(page,'state=released')==0
    assert drill(page,'active=1')==4
