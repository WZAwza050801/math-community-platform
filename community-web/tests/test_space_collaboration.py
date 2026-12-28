"""Research workspace revision, restore, draft ownership, and access lifetime."""
from contextlib import closing

from site_app.db import connect
from test_campus_social import post, visit, befriend
from test_campus_spaces import create_space
from test_trial_corrections import editions


def pair(client):
    room = create_space(client)
    befriend(client)
    assert post(client,'member','invite',path=room).status_code == 303
    assert post(client,'peer','join',path=room).status_code == 303
    return room


def test_history_compare_and_safe_restore(editions):
    c, out = editions
    room = pair(c)
    history = room + '/history'
    assert visit(c,'member',history).status_code == 200
    assert post(c,'member','note',path=room,revision=0,body='第一版 <script>bad()</script>').status_code == 303
    assert post(c,'peer','note',path=room,revision=1,body='第二版').status_code == 303
    old = visit(c,'peer',history+'?version=1')
    assert 'no-store' in old.headers['cache-control']
    assert '第一版' in old.text and '第二版' in old.text and '<script>bad()' not in old.text
    assert visit(c,'staff',history+'?version=1').status_code == 404
    assert post(c,'staff','restore',path=room,revision=2,version=1).status_code == 404
    assert post(c,'member','restore',path=room,revision=1,version=1).status_code == 409
    assert post(c,'member','restore',path=room,revision=2,version=1,csrf='peer').status_code == 403
    assert post(c,'member','restore',path=room,revision=2,version=1,body='忽略').status_code == 303
    assert visit(c,'peer',room+'/check').json()['revision']==3
    assert '第一版' in visit(c,'peer',room).text
    assert '第二版' in visit(c,'member',history+'?version=2').text
    assert visit(c,'member',history+'?version=5').status_code==404
    other = create_space(c)
    assert visit(c,'member',other+'/history?version=1').status_code==404
    assert post(c,'member','remove',path=room).status_code == 303
    assert visit(c,'peer',history).status_code == 404
    assert post(c,'member','dissolve',path=room).status_code == 303
    with closing(connect(out/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM room_note_versions').fetchone()[0]==0


def test_drafts_are_private_versioned_and_bound_to_membership(editions):
    c, out = editions
    room = pair(c)
    def draft(who, text, key='', **kw):
        return post(c,who,'draft',path=room+'/draft',body=text,base=0,draftKey=key,**kw)
    assert draft('peer','未授权',csrf='member').status_code==403
    assert draft('staff','未授权').status_code==404
    assert draft('peer','x'*16001).status_code==422
    saved = draft('peer','我的私人草稿')
    assert saved.status_code==200 and 'no-store' in saved.headers['cache-control']
    key=saved.json()['key']
    assert '我的私人草稿' in visit(c,'peer',room).text
    assert '我的私人草稿' not in visit(c,'member',room).text
    assert '我的私人草稿' not in visit(c,'peer',room+'/history').text
    assert visit(c,'member',room+'/check').json()['latest']==0
    assert draft('peer','冲突稿').status_code==409
    assert draft('member','冲突稿',key).status_code==409
    assert post(c,'member','note',path=room,revision=0,body='组内更新').status_code==303
    page=visit(c,'peer',room).text
    assert '我的私人草稿' in page and '组内更新' in page
    updated=draft('peer','仍然保留',key)
    assert updated.status_code==200 and updated.json()['key']!=key
    assert post(c,'peer','note',path=room,revision=0,body='我的合并',draftKey=key).status_code==409
    assert post(c,'peer','note',path=room,revision=1,body='完成合并',draftKey=updated.json()['key']).status_code==303
    assert '仍然保留' not in visit(c,'peer',room).text
    assert draft('peer','临时笔记').status_code==200
    assert post(c,'member','remove',path=room).status_code==303
    assert draft('peer','失效').status_code==404
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute('SELECT 1 FROM room_private_drafts').fetchone()


def test_upgrade_and_pending_invitation(editions):
    c, out = editions
    room=create_space(c)
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("UPDATE research_rooms SET note='旧站笔记',revision=9")
    assert '旧站笔记' in visit(c,'member',room+'/history').text
    assert post(c,'member','note',path=room,revision=9,body='新版本').status_code==303
    assert '旧站笔记' in visit(c,'member',room+'/history?version=9').text
    assert visit(c,'member',room+'/history?version=8').status_code==404
    befriend(c)
    assert post(c,'member','invite',path=room).status_code==303
    assert visit(c,'peer',room+'/history').status_code==404
    with closing(connect(out/'index.sqlite')) as db,db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c,'member',room+'/history').status_code==404


def test_pagination_and_newer_draft_survive_older_tab(editions):
    c, out = editions
    room = create_space(c)
    path = room + '/draft'
    old = post(c, 'member', 'draft', path=path, body='草稿一', base=0).json()['key']
    new = post(c, 'member', 'draft', path=path, body='草稿二', base=0, draftKey=old).json()['key']
    assert post(c, 'member', 'discard', path=path, draftKey=old).status_code == 409
    assert post(c, 'member', 'note', path=room, body='第一版', revision=0, draftKey=old).status_code == 303
    assert '草稿二' in visit(c, 'member', room).text
    assert post(c, 'member', 'discard', path=path, draftKey=new).status_code == 200
    assert '草稿二' not in visit(c, 'member', room).text
    rid = room.rsplit('/', 1)[1]
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.executemany('INSERT INTO room_note_versions(room,revision,body) VALUES(?,?,?)',
                       [(rid, i, f'内容 {i}') for i in range(2, 24)])
        db.execute("UPDATE research_rooms SET note='内容 23', revision=23 WHERE id=?", (rid,))
    history = room + '/history'
    first = visit(c, 'member', history)
    assert '?before=4' in first.text and '?version=3"' not in first.text
    second = visit(c, 'member', history + '?before=4')
    assert '?version=3"' in second.text and '?version=4"' not in second.text
    assert '第一版' in visit(c, 'member', history + '?version=1').text
