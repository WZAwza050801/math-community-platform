"""Member-only proof timelines, revision comparisons and review decisions."""
from contextlib import closing
import re

from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def create_item(c, proof, body):
    r = post(c, 'member', 'create', path=proof, body=body)
    assert r.status_code == 303
    item = r.headers['location'].split('#item-')[1]
    return item, proof+'/'+item+'/review'


def check_notice(c, actor, path, query=''):
    inbox = visit(c, actor, '/account/notifications'+query).text
    notice = next(li for li in inbox.split('</li>') if '查看证明步骤' in li)
    read = re.search(r'action="(/account/notifications/[^"]+/read)"', notice)
    assert read
    hop = c.post(read[1], data={'csrf': actor}, follow_redirects=False)
    assert hop.status_code == 303 and hop.headers['location'] == path
    assert path in visit(c, actor, '/account/notifications'+query).text


def test_steps_review_and_compare(editions):
    c, _ = editions
    proof = pair(c)+'/proof'
    assert '还没有证明步骤' in visit(c, 'peer', proof).text
    first, first_link = create_item(c, proof, '先固定两个区域')
    before = '公共边界计两次\n\n$$\nx^2\n$$\n\n<script>alert(0)</script> @peer'
    item, link = create_item(c, proof, before)
    check_notice(c, 'peer', link, '?kind=mention')
    page = visit(c, 'peer', proof)
    assert 'no-store' in page.headers['cache-control']
    assert first_link in page.text and link in page.text and 'id="item-'+item+'"' in page.text
    assert visit(c, 'member', proof+'?scope=invalid').status_code == 422
    assert '当前状态下暂无步骤' in visit(c, 'member', proof+'?scope=approved').text
    assert '等待复核' in visit(c, 'member', link).text
    review = visit(c, 'peer', link)
    assert 'no-store' in review.headers['cache-control'] and '证明复核' in review.text
    assert '先固定两个区域' not in review.text and '复核这一步' in review.text
    assert '<script>alert' not in review.text and '修订这一步' not in review.text
    assert post(c, 'peer', 'revise', path=link, item=item, version=1, body=' ').status_code == 422
    decision = post(c, 'peer', 'revise', path=link, item=item, version=1, body='请核查重复计数')
    assert decision.status_code == 303 and decision.headers['location'] == link
    check_notice(c, 'member', link)
    filtered = visit(c, 'member', proof+'?scope=revise').text
    assert '步骤 2' in filtered and first_link not in filtered and '请核查重复计数' in filtered
    assert '本次复核' in visit(c, 'member', link).text
    assert post(c, 'member', 'edit', path=link, item=item, version=2, body=before.replace('两', '一')).status_code == 303
    comparison = visit(c, 'peer', link).text
    assert '<del>两</del>' in comparison and '<ins>一</ins>' in comparison
    assert '共同公式' in comparison and '上次复核' in comparison and '<script>alert' not in comparison
    assert '本次复核' not in comparison and 'data-state="pending"' in comparison
    assert post(c, 'peer', 'approve', path=link, item=item, version=3).status_code == 303
    assert '复核结论 · 已复核' in visit(c, 'member', link).text
    assert link in visit(c, 'peer', proof+'?scope=approved').text
    assert post(c, 'peer', 'approve', path=link, item=item, version=4).status_code == 409
    assert post(c, 'peer', 'comment', path=link, item=item, version=4, body='归档备注').status_code == 303
    assert '归档备注' in visit(c, 'member', link).text
    assert '归档备注' not in visit(c, 'member', first_link).text


def test_review_access_and_identity(editions):
    c, out = editions
    room = create_space(c)
    proof = room+'/proof'
    item, link = create_item(c, proof, '内部推导')
    other, _ = create_item(c, proof, '相邻步骤')
    task, _ = create_item(c, room+'/tasks', '待认领的任务')
    for path in (create_space(c)+'/proof/'+item+'/review', proof+'/'+task+'/review',
                 proof+'/0/review', proof+'/abc/review', proof+'/9223372036854775808/review'):
        assert visit(c, 'member', path).status_code == 404
    assert visit(c, 'staff', link).status_code == 404
    befriend(c)
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert visit(c, 'peer', link).status_code == 404
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert post(c, 'peer', 'approve', path=link, csrf='member', item=item, version=1).status_code == 403
    assert post(c, 'member', 'approve', path=link, item=item, version=1).status_code == 403
    assert post(c, 'member', 'revise', path=link, item=item, version=1, body='自审').status_code == 403
    assert post(c, 'peer', 'edit', path=link, item=item, version=1, body='越权').status_code == 403
    assert post(c, 'peer', 'approve', path=link, item=other, version=1).status_code == 404
    assert post(c, 'peer', 'create', path=link, body='插入').status_code == 404
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', link).status_code == 404
    assert post(c, 'peer', 'approve', path=link, item=item, version=1).status_code == 404
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', link).status_code == 404


def test_stale_review_and_hidden_opinion(editions):
    c, out = editions
    proof = pair(c)+'/proof'
    item, link = create_item(c, proof, '旧稿')
    assert post(c, 'member', 'edit', path=link, item=item, version=1, body='新稿').status_code == 303
    c.cookies.set('session', 'peer')
    def review(version):
        return c.post(link, headers={'X-Work-Form': '1'}, data=dict(
            csrf='peer', action='revise', item=item, version=version, body='仅限交流的意见'))
    assert review(1).status_code == 409
    ok = review(2)
    assert ok.status_code == 200 and ok.json()['href'] == link
    assert '仅限交流的意见' in visit(c, 'member', link).text
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('member','peer')")
    assert '仅限交流的意见' not in visit(c, 'member', link).text
    assert '仅限交流的意见' not in visit(c, 'member', proof).text
