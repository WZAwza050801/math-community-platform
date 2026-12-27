"""Real-time room functions with disposable users and an isolated trial."""
from contextlib import closing
from io import BytesIO

from PIL import Image

from site_app.db import connect
from test_campus_social import post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_space_workroom import draw
from test_trial_corrections import editions


def test_room_entry_and_revocation(editions):
    c, _ = editions
    room = pair(c)
    home = visit(c, 'member', room).text
    for suffix in ['/chat', '/document', '/board/history']:
        assert room+suffix in home
        assert visit(c, 'peer', room+suffix).status_code == 200
        assert visit(c, 'staff', room+suffix).status_code == 404
    assert post(c, 'member', 'remove', path=room).status_code == 303
    for suffix in ['/chat/messages', '/document/state', '/board/history/state']:
        assert visit(c, 'peer', room+suffix).status_code == 404
        assert draw(c, 'peer', room+suffix).status_code == 404
        assert draw(c, 'member', room+suffix, csrf='peer').status_code == 403


def test_chat_retry_reply_unread_and_block(editions):
    c, out = editions
    room = pair(c)
    path = room+'/chat/messages'
    msg = dict(key='a'*32, body='@peer 试试 $x^2$')
    first = draw(c, 'member', path, **msg).json()['id']
    assert draw(c, 'member', path, **msg).json()['id'] == first
    assert draw(c, 'member', path, key=msg['key'], body='changed').status_code == 409
    assert '查看群聊' in visit(c, 'peer', '/account/notifications').text
    assert '群聊（1）' in visit(c, 'peer', room).text
    reply = dict(key='b'*32, body='回复', reply=first)
    assert draw(c, 'member', create_space(c)+'/chat/messages', **reply).status_code == 404
    assert draw(c, 'peer', path, **reply).status_code == 200
    page = visit(c, 'peer', path)
    assert 'no-store' in page.headers['cache-control']
    assert len(page.json()['messages']) == 2 and msg['body'] in page.text
    assert draw(c, 'peer', path, action='read', through=first).status_code == 200
    assert '群聊（1）' not in visit(c, 'peer', room).text
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','member')")
    assert visit(c, 'peer', path).status_code == 404


def test_chat_attachment_and_member_isolation(editions):
    c, _ = editions
    room = pair(c)
    path = room+'/chat/messages'
    buf = BytesIO()
    Image.new('RGB', (40, 20), 'green').save(buf, format='PNG')
    c.cookies.set('session', 'member')
    sent = c.post(path, data={'csrf':'member', 'key':'c'*32}, files={'image':('plot.png',buf.getvalue(),'image/png')})
    assert sent.status_code == 200
    image = path+'/'+str(sent.json()['id'])+'/image'
    assert visit(c, 'peer', image).headers['content-type'] == 'image/png'
    assert visit(c, 'staff', image).status_code == 404
    assert visit(c, 'member', image.replace(room,create_space(c))).status_code == 404
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', image).status_code == 404


def sync(c, who, path, version, changes, **extra):
    return draw(c, who, path, client='a'*32, version=version, base=0, changes=changes, **extra)


def test_document_concurrent_operations_utf16_and_publish(editions):
    c, _ = editions
    room = pair(c)
    path = room+'/document/state'
    assert visit(c, 'member', path).json()['version'] == 0
    first = sync(c, 'member', path, 0, [[[0,'推导🧮','第二行']]])
    assert first.json()['version'] == 1
    stale = sync(c, 'peer', path, 0, [[[0,'不应覆盖']]]).json()
    assert stale['version'] == 1 and len(stale['updates']) == 1
    assert sync(c, 'peer', path, 1, [[3,[1,'x'],4]]).status_code == 422
    assert sync(c, 'peer', path, 1, [[4,[0,'！'],4]]).json()['version'] == 2
    assert visit(c, 'member', path).json()['body'] == '推导🧮！\n第二行'
    assert sync(c, 'peer', path, 2, [[1]]).status_code == 422
    assert sync(c, 'peer', path, 2, [[[0,'x'*16001],9]]).status_code == 422
    assert sync(c, 'peer', path, 2, [[9], [8]]).status_code == 422
    conflict = draw(c, 'member', path, action='publish', version=1, revision=0)
    assert conflict.status_code == 409 and '对照' in conflict.json()['message']
    assert draw(c, 'member', path, action='publish', version=2, revision=0).status_code == 200
    assert '推导' in visit(c, 'peer', room+'/note').text
    assert post(c, 'member', 'note', path=room, revision=1, body='另一个版本').status_code == 303
    assert draw(c, 'peer', path, action='publish', version=2, revision=1).status_code == 409
    assert draw(c, 'peer', path, action='publish', version=2, revision=2).status_code == 409
    assert '另一个版本' in visit(c, 'peer', room+'/note').text
    assert '推导' in visit(c, 'member', path).json()['body']


def test_board_replay_snapshot_restore_and_stale_guard(editions):
    c, _ = editions
    room = pair(c)
    path = room+'/board/state'
    history = room+'/board/history/state'
    pen = dict(action='add', key='a'*32, tool='pen', color='ink', points=[[22,35],[120,66]])
    ident = draw(c, 'peer', path, **pen).json()['id']
    assert draw(c, 'peer', history, action='pin', seq=1, name='引理一').status_code == 200
    assert draw(c, 'member', path, action='erase', id=ident).status_code == 200
    page = visit(c, 'member', history).json()
    assert page['head'] == 2 and page['pins'][0]['name'] == '引理一'
    assert page['events'][0]['mark']['points'] == pen['points']
    assert page['events'][1]['mark']['gone']
    assert draw(c, 'peer', history, action='restore', seq=1, head=2).status_code == 403
    conflict = draw(c, 'member', history, action='restore', seq=1, head=1)
    assert conflict.status_code == 409 and '白板已更新' in conflict.json()['message']
    assert 'no-store' in conflict.headers['cache-control']
    assert draw(c, 'member', history, action='restore', seq=1, head=2).status_code == 200
    restored = visit(c, 'peer', path+'?since=2').json()
    assert restored['seq'] > 2 and restored['marks'][-1]['mine']
    assert visit(c, 'member', history+'?at=2').json()['events'][-1]['seq'] == 2
    assert draw(c, 'member', history, action='restore', seq=2, head=restored['seq']).status_code == 200
    assert not visit(c, 'member', path).json()['marks']
    assert visit(c, 'member', create_space(c)+'/board/history/state?at=1').status_code == 404


def test_paged_history_and_replay_after_restart(editions):
    from site_app.db import init_db
    from site_app.space_board import modify
    c, out = editions
    room = pair(c)
    rid = room.rsplit('/',1)[-1]
    path = room+'/board/history/state'
    with closing(connect(out/'index.sqlite')) as db, db:
        row = db.execute('SELECT * FROM research_rooms WHERE id=?',(rid,)).fetchone()
        for i in range(84):
            modify(db,row,'member',dict(action='add',key=f'{i:032x}',tool='pen',color='ink',points=[[i,0],[i,90]]))
    packet = visit(c,'peer',path).json()
    assert packet['older']==4 and len(packet['base'])==4 and len(packet['events'])==80
    assert visit(c,'peer',path+'?at=4').json()['events'][0]['seq']==1
    assert draw(c,'member',path,action='restore',seq=4,head=84).status_code==200
    init_db(out/'index.sqlite')
    assert len(visit(c,'peer',room+'/board/state').json()['marks'])==4
    assert visit(c,'peer',path+'?at=84').json()['head']>84


def test_chat_pagination_and_blocked_ordinary_members(editions):
    from test_campus_social import befriend
    c, out = editions
    room = pair(c)
    befriend(c,'reviewer')
    assert post(c,'member','invite','reviewer',path=room).status_code == 303
    assert post(c,'reviewer','join',path=room).status_code == 303
    path = room+'/chat/messages'
    with closing(connect(out/'index.sqlite')) as db, db:
        db.executemany("""INSERT INTO room_chat(room,actor,body,created,client_key)
                      VALUES(?,'peer','private comment','2026-12-27T00:00:00Z',?)""",
                      [(room.rsplit('/',1)[-1],str(i)) for i in range(65)])
    reply = draw(c,'member',path,key='e'*32,reply=1,body='reply')
    assert reply.status_code == 200
    packet = visit(c,'reviewer',path).json()
    assert packet['more'] and len(packet['messages'])==60
    assert visit(c,'reviewer',path+'?known='+packet['stamp']).json()['unchanged']
    assert len(visit(c,'reviewer',path+'?before=7').json()['messages'])==6
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','reviewer')")
    after = visit(c,'reviewer',path+'?known='+packet['stamp']).json()
    assert len(after['messages'])==1 and after['messages'][0]['quote']==''
    assert draw(c,'reviewer',path,key='f'*32,reply=1,body='test').status_code==404
