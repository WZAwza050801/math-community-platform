"""Task index, deep links, scope boundaries and collaboration in synthetic rooms."""
import re
from contextlib import closing

from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def create(c, tasks, body, who='', panel=None):
    r = post(c, 'member', 'create', path=panel or tasks, body=body, assignee=who)
    assert r.status_code == 303
    return r.headers['location'].split('#item-')[1]


def open_notice(c, actor, target):
    inbox = visit(c, actor, '/account/notifications').text
    notice = next(li for li in inbox.split('</li>') if '查看任务' in li)
    read = re.search(r'action="(/account/notifications/[^"]+/read)"', notice)
    assert read
    hop = c.post(read[1], data={'csrf': actor}, follow_redirects=False)
    assert hop.status_code == 303 and hop.headers['location'] == target
    assert target in visit(c, actor, '/account/notifications').text


def test_list_scopes_detail_and_notifications(editions):
    c, _ = editions
    room = pair(c)
    tasks = room+'/tasks'
    assert '尚无任务' in visit(c, 'member', tasks).text
    item = create(c, tasks, '核查边界 $x>0$ <script>bad()</script>', 'peer')
    path = tasks+'/'+item
    other = create(c, tasks, '查原文')
    page = visit(c, 'peer', tasks)
    assert '任务列表' in page.text and path in page.text and 'no-store' in page.headers['cache-control']
    assert 'id="item-'+item+'"' in page.text and '查原文' in page.text
    open_notice(c, 'peer', path)
    mine = visit(c, 'peer', tasks+'?scope=mine').text
    assert '核查边界' in mine and '查原文' not in mine
    opened = visit(c, 'peer', tasks+'?scope=open').text
    assert '核查边界' not in opened and '查原文' in opened
    assert visit(c, 'member', tasks+'?scope=xxxx').status_code == 422
    assert '此分类暂无任务' in visit(c, 'peer', tasks+'?scope=doing').text
    info = visit(c, 'peer', path)
    assert 'no-store' in info.headers['cache-control'] and '任务详情' in info.text
    assert '核查边界' in info.text and '查原文' not in info.text and '<script>bad()' not in info.text
    assert '编辑与改派' not in info.text and '更新进度' in info.text
    assert '编辑与改派' in visit(c, 'member', path).text
    changed = post(c, 'peer', 'status', path=path, item=item, state='doing', version=1)
    assert changed.status_code == 303 and changed.headers['location'] == path
    assert path in visit(c, 'peer', tasks+'?scope=doing').text
    assert post(c, 'member', 'status', path=path, item=item, state='done', version=1).status_code == 409
    assert post(c, 'peer', 'comment', path=path, item=item, body='已检查 @member', version=2).status_code == 303
    open_notice(c, 'member', path)
    assert '已检查 @member' in visit(c, 'member', path).text
    assert '已检查 @member' not in visit(c, 'member', tasks).text
    assert '已检查 @member' not in visit(c, 'member', tasks+'/'+other).text


def test_detail_scope_csrf_and_roles(editions):
    c, out = editions
    room = create_space(c)
    tasks = room+'/tasks'
    item = create(c, tasks, '内部任务')
    path = tasks+'/'+item
    other = create(c, tasks, '另一个任务')
    proof = create(c, tasks, '证明数据', panel=room+'/proof')
    for route in (create_space(c)+'/tasks/'+item, tasks+'/'+proof, tasks+'/0', tasks+'/abc', tasks+'/9223372036854775808'):
        assert visit(c, 'member', route).status_code == 404
    assert visit(c, 'staff', path).status_code == 404
    befriend(c)
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert visit(c, 'peer', path).status_code == 404
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert post(c, 'peer', 'claim', path=path, item=item, csrf='member', version=1).status_code == 403
    assert post(c, 'peer', 'claim', path=path, item=other, version=1).status_code == 404
    assert post(c, 'member', 'create', path=path, body='无效').status_code == 404
    assert post(c, 'peer', 'status', path=path, item=item, version=1, state='done').status_code == 403
    assert post(c, 'peer', 'claim', path=path, item=item, version=1).status_code == 303
    assert post(c, 'peer', 'edit', path=path, item=item, version=2, body='越权').status_code == 403
    stamp = visit(c, 'member', room+'/check?panel=tasks').json()['stamp']
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'member', room+'/check?panel=tasks').json()['stamp'] != stamp
    assert path in visit(c, 'member', tasks+'?scope=open').text
    assert visit(c, 'peer', path).status_code == 404
    assert post(c, 'peer', 'claim', path=path, item=item, version=3).status_code == 404
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', path).status_code == 404


def test_edit_history_and_form_response(editions):
    c, _ = editions
    tasks = pair(c)+'/tasks'
    item = create(c, tasks, '原始任务')
    path = tasks+'/'+item
    c.cookies.set('session', 'member')
    def edit(version):
        return c.post(path, headers={'X-Work-Form': '1'}, data=dict(
            csrf='member', action='edit', item=item, version=version, body='修改后任务', assignee='peer'))
    ok = edit(1)
    assert ok.status_code == 200 and ok.json()['href'] == path
    stale = edit(1)
    assert stale.status_code == 409 and '已更新' in stale.json()['message']
    detail = visit(c, 'peer', path).text
    assert '修改前的内容' in detail and '原始任务' in detail and '修改后任务' in detail
    assert '原始任务' not in visit(c, 'peer', tasks).text
    assert post(c, 'peer', 'status', path=path, item=item, version=2, state='done').status_code == 303
    assert path in visit(c, 'peer', tasks+'?scope=done').text
    assert path not in visit(c, 'peer', tasks+'?scope=todo').text
