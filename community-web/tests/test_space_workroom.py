"""End-to-end checks on isolated accounts, never the campus database."""
from contextlib import closing
import re

from site_app.db import connect
from test_campus_social import post, visit, befriend
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def test_task_assignment_scope_and_conflicts(editions):
    c, _ = editions
    room = pair(c)
    path = room + '/tasks'
    assert path in visit(c, 'member', room).text
    assert visit(c, 'staff', path).status_code == 404
    assert post(c, 'member', 'create', path=path, body='未入组', assignee='staff').status_code == 422
    assert post(c, 'member', 'create', path=path, body='读引理', assignee='peer', csrf='peer').status_code == 403
    create = post(c, 'member', 'create', path=path, body='读引理', assignee='peer')
    assert create.status_code == 303
    tid = create.headers['location'].split('#item-')[1]
    assert '读引理' in visit(c, 'peer', path).text
    assert '指派' in visit(c, 'peer', '/account/notifications').text
    assert post(c, 'peer', 'status', path=path, item=tid, version=1, state='doing').status_code == 303
    assert post(c, 'member', 'status', path=path, item=tid, version=1, state='done').status_code == 409
    assert post(c, 'peer', 'status', path=path, item=tid, version=2, state='done').status_code == 303
    assert post(c, 'peer', 'edit', path=path, item=tid, version=3, body='替换', assignee='member').status_code == 403
    other = create_space(c)
    assert post(c, 'member', 'status', path=other+'/tasks', item=tid, version=3, state='todo').status_code == 404
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert post(c, 'member', 'claim', path=path, item=tid, version=4).status_code == 303
    assert '查看任务' not in visit(c, 'peer', '/account/notifications').text


def test_step_review_revision_and_comments(editions):
    c, _ = editions
    room = pair(c)
    path = room + '/proof'
    r = post(c, 'member', 'create', path=path, body='引理 $x>0$ <script>bad()</script>')
    assert r.status_code == 303
    sid = r.headers['location'].split('#item-')[1]
    def change(who, action, version=1, **values):
        return post(c, who, action, path=path, item=sid, version=version, **values)
    assert change('member', 'approve').status_code == 403
    assert change('peer', 'revise').status_code == 422
    assert change('peer', 'revise', body='缺少边界').status_code == 303
    assert change('peer', 'edit', 2, body='代写').status_code == 403
    assert change('member', 'edit', 2, body='已补充边界').status_code == 303
    assert change('peer', 'approve', 2).status_code == 409
    assert change('peer', 'approve', 3).status_code == 303
    assert change('member', 'comment', 4, body='谢谢 @peer').status_code == 303
    page = visit(c, 'peer', path)
    assert 'no-store' in page.headers['cache-control']
    assert '已复核' in page.text and '缺少边界' in page.text and '谢谢 @peer' in page.text
    assert '<script>bad()' not in page.text
    assert change('member', 'edit', 4, body='重新改写').status_code == 303
    assert 'data-state="pending"' in visit(c, 'peer', path).text
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert change('peer', 'comment', 5, body='越权').status_code == 404


def test_room_mentions_deduplicate_and_disappear_on_revocation(editions):
    c, out = editions
    room = pair(c)
    assert post(c, 'member', 'discuss', path=room, body='私密引理，@peer @PEER @staff @member').status_code == 303
    inbox = '/account/notifications?kind=mention'
    page = visit(c, 'peer', inbox)
    assert page.text.count('查看讨论') == 1 and '私密引理' not in page.text
    endpoint = re.search('action="(/account/notifications/[^"]+/read)"', page.text)[1]
    assert post(c, 'peer', 'read', path=endpoint).headers['location'].startswith(room+'#entry-')
    assert '查看讨论' not in visit(c, 'staff', inbox).text
    assert '查看讨论' not in visit(c, 'member', inbox).text
    assert post(c, 'member', 'progress', path=room, body='x@peer.test').status_code == 303
    assert visit(c, 'peer', inbox).text.count('查看讨论') == 1
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert room not in visit(c, 'peer', inbox).text
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute("SELECT 1 FROM notifications WHERE event_key LIKE 'space-mention:%'").fetchone()


def draw(c, who, path, **data):
    c.cookies.set('session', who)
    return c.post(path, json=dict(csrf=who) | data, follow_redirects=False)


def test_board_concurrent_append_replay_erase_and_revocation(editions):
    c, out = editions
    room = pair(c)
    path = room + '/board/state'
    assert visit(c, 'peer', room+'/board').status_code == 200
    pen = dict(action='add', key='a'*32, tool='pen', color='ink', points=[[3,4],[40,50]])
    label = dict(action='add', key='b'*32, tool='math', color='blue', points=[[45,49]], text='x^2')
    assert draw(c, 'staff', path, **pen).status_code == 404
    assert draw(c, 'peer', path, csrf='member', **pen).status_code == 403
    assert draw(c, 'member', path, **pen).status_code == 200
    assert draw(c, 'peer', path, **label).status_code == 200
    assert draw(c, 'member', path, **pen).status_code == 200
    full = visit(c, 'member', path)
    assert 'no-store' in full.headers['cache-control']
    assert len(full.json()['marks']) == 2 and full.json()['seq'] == 2
    first = full.json()['marks'][0]['id']
    assert len(visit(c, 'peer', path+'?since=1').json()['marks']) == 1
    assert draw(c, 'peer', path, action='erase', id=first).status_code == 403
    other = create_space(c)
    assert draw(c, 'member', other+'/board/state', action='erase', id=first).status_code == 404
    assert draw(c, 'member', path, action='erase', id=first).status_code == 200
    assert visit(c, 'peer', path+'?since=2').json()['marks'] == [{'id': first, 'gone': True}]
    assert len(visit(c, 'peer', path).json()['marks']) == 1
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', path).status_code == 404
    assert draw(c, 'peer', path, **label).status_code == 404
    assert post(c, 'member', 'dissolve', path=room).status_code == 303
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute("SELECT 1 FROM room_marks").fetchone()


def test_board_shape_validation_and_pending_invite(editions):
    c, out = editions
    room = create_space(c)
    befriend(c)
    post(c, 'member', 'invite', path=room)
    path = room + '/board/state'
    assert visit(c, 'peer', path).status_code == 404
    valid = dict(action='add', key='c'*32, tool='line', color='green', points=[[0,0],[100,300]])
    for bad in [dict(tool='html'),dict(color='url(x)'),dict(points=[[0,0],[-1,1]]),
                dict(points=[[1,2]]*1000),dict(key='bad'),dict(tool='math',points=[[0,0]],text='x'*301)]:
        assert draw(c, 'member', path, **(valid | bad)).status_code == 422
    assert draw(c, 'member', path, **valid).status_code == 200
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', path).status_code == 404
    assert visit(c, 'member', room+'/tasks').status_code == 404
    assert visit(c, 'member', room+'/proof').status_code == 404


def test_restricted_member_and_blocked_mentions(editions):
    c, out = editions
    room = pair(c)
    befriend(c, 'reviewer')
    post(c, 'member', 'invite', handle='reviewer', path=room)
    assert post(c, 'reviewer', 'join', path=room).status_code == 303
    tasks = room + '/tasks'
    notice = '/account/notifications?kind=mention'
    task = post(c, 'member', 'create', path=tasks, body='待认领')
    tid = task.headers['location'].split('#item-')[1]
    assert post(c, 'peer', 'claim', path=tasks, item=tid, version=1).status_code == 303
    assert post(c, 'reviewer', 'claim', path=tasks, item=tid, version=1).status_code == 409
    assert post(c, 'reviewer', 'status', path=tasks, item=tid, version=2, state='done').status_code == 403
    assert post(c, 'peer', 'discuss', path=room, body='@reviewer').status_code == 303
    assert '查看讨论' in visit(c, 'reviewer', notice).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('reviewer','peer')")
    assert post(c, 'peer', 'discuss', path=room, body='@reviewer').status_code == 303
    assert '查看讨论' not in visit(c, 'reviewer', notice).text
    assert post(c, 'peer', 'create', path=tasks, body='改派', assignee='reviewer').status_code == 422
    assert post(c, 'member', 'dissolve', path=room).status_code == 303
    with closing(connect(out / 'index.sqlite')) as db:
        for table in ('room_work', 'room_work_log', 'room_alerts'):
            assert not db.execute('SELECT 1 FROM '+table).fetchone()
        assert not db.execute('PRAGMA foreign_key_check').fetchone()
