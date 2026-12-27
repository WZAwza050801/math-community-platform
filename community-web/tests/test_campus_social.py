"""Campus-only friendship consent, privacy and existing thread policy."""
from contextlib import closing

from site_app.db import connect
from test_trial_corrections import editions

FRIENDS = '/account/friends'
DM = '/account/messages'


def visit(c, who, path=FRIENDS):
    c.cookies.set('session', who)
    return c.get(path, follow_redirects=False)


def post(c, who, action, handle='peer', path=FRIENDS, **values):
    c.cookies.set('session', who)
    return c.post(path, data={'action': action, 'handle': handle, 'csrf': who, **values}, follow_redirects=False)


def befriend(c, handle='peer'):
    assert post(c, 'member', 'request', handle).status_code == 303
    assert post(c, handle, 'accept', 'member').status_code == 303


def test_consent_and_private_groups(editions):
    c, _ = editions
    assert c.get(FRIENDS, follow_redirects=False).status_code == 303
    assert post(c, 'member', 'request', csrf='peer').status_code == 403
    assert post(c, 'member', 'request', 'member').status_code == 422
    assert post(c, 'member', 'request', '@peer').status_code == 303
    assert post(c, 'member', 'accept').status_code == 409
    assert post(c, 'staff', 'accept').status_code == 409
    assert post(c, 'peer', 'request', 'member').status_code == 409
    assert '同意申请' in visit(c, 'peer').text
    assert '好友申请' in visit(c, 'peer', '/account/notifications').text
    assert post(c, 'peer', 'decline', 'member').status_code == 303
    assert post(c, 'member', 'request').status_code == 303
    assert post(c, 'member', 'cancel').status_code == 303
    befriend(c)
    assert post(c, 'member', 'label', alias='我的搭档', circle='代数讨论').status_code == 303
    mine = visit(c, 'member')
    assert 'no-store' in mine.headers['cache-control']
    assert '我的搭档' in mine.text and '代数讨论' in mine.text
    assert '我的搭档' not in visit(c, 'peer').text
    assert '代数讨论' not in visit(c, 'staff').text
    assert post(c, 'peer', 'remove', 'member').status_code == 303
    assert '我的搭档' not in visit(c, 'member').text


def test_friends_policy_and_block(editions):
    c, out = editions
    first = post(c, 'member', 'start', path=DM+'/start', msgCsrf='member')
    thread = first.headers['location']
    assert post(c, 'peer', 'prefs', path=DM+'/prefs', msgCsrf='peer', receivePolicy='friends').status_code == 303
    def send():
        return post(c, 'member', 'send', path=thread+'/send', msgCsrf='member', body='Hi')
    assert send().status_code == 403
    assert post(c, 'member', 'start', path=DM+'/start', msgCsrf='member').status_code == 403
    befriend(c)
    assert send().status_code == 303
    assert post(c, 'member', 'remove').status_code == 303
    assert send().status_code == 403
    befriend(c)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','member')")
        assert db.execute('SELECT COUNT(*) FROM campus_friends').fetchone()[0] == 0
    assert send().status_code == 403
    assert post(c, 'member', 'request').status_code == 403


def test_private_sync_and_images(editions):
    from io import BytesIO
    from PIL import Image

    c, out = editions
    sync = '/api/v1/me/messages/live'
    assert c.get(sync).status_code == 401
    thread = post(c, 'member', 'start', path=DM+'/start', msgCsrf='member').headers['location']
    visit(c, 'peer', DM)
    assert c.get(sync, headers={'X-Mathesis-Owner':'member'}).status_code == 403
    def poll(actor, revision=''):
        c.cookies.set('session', actor)
        r = c.get(sync, params=dict(since=revision,wait=0), headers={'X-Mathesis-Owner':actor})
        assert r.status_code == 200 and 'no-store' in r.headers['cache-control']
        assert 'secret-text' not in r.text
        return r.json()
    before = poll('peer')['revision']
    third = poll('staff')['revision']
    buf = BytesIO()
    Image.new('RGB',(8,8)).save(buf,format='PNG')
    c.cookies.set('session','member')
    def send(raw):
        return c.post(thread+'/send', data=dict(msgCsrf='member',body='secret-text $x$'),
                      files={'image':('note.png',raw,'image/png')},follow_redirects=False)
    assert send(b'not an image').status_code == 422
    assert send(buf.getvalue()).status_code == 303
    after = poll('peer',before)
    assert after['changed'] and not poll('peer', after['revision'])['changed']
    assert not poll('staff',third)['changed']
    assert '对方未读' in visit(c,'member',thread).text
    snapshot = poll('member')['revision']
    detail = visit(c,'peer',thread)
    assert 'data-live-status' in detail.text
    with closing(connect(out / 'index.sqlite')) as db:
        mid = db.execute('SELECT id FROM dm_messages').fetchone()[0]
    image = thread+'/images/'+str(mid)
    assert image in detail.text
    assert c.get(image).headers['content-type'] == 'image/png'
    assert poll('member',snapshot)['changed']
    assert visit(c,'staff',image).status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute('DELETE FROM dm_messages')
        assert not db.execute('SELECT 1 FROM dm_images').fetchall()


SPACES = '/account/spaces'


def test_spaces_by_consent_and_optimistic_notes(editions):
    c, out = editions
    assert post(c, 'member', 'create', path=SPACES, uid='b', title='hidden').status_code == 404
    made = post(c, 'member', 'create', path=SPACES, uid='a', title='小组讨论')
    assert made.status_code == 303
    room = made.headers['location']
    assert visit(c, 'peer', room).status_code == 404
    assert post(c, 'member', 'invite', path=room).status_code == 403
    befriend(c)
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert '小组讨论' in visit(c, 'peer', SPACES).text
    assert visit(c, 'peer', room).status_code == 404
    assert post(c, 'staff', 'join', path=room).status_code == 404
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert visit(c, 'peer', room+'/check').json()['handle'] == 'peer'
    assert post(c, 'peer', 'note', path=room, revision=0, body='shared-lemma $a$').status_code == 303
    conflict = post(c, 'member', 'note', path=room, revision=0, body='草稿尚未保存')
    assert conflict.status_code == 409 and '草稿尚未保存' in conflict.text
    assert post(c, 'peer', 'discuss', path=room, body='<script>hidden</script>').status_code == 303
    assert post(c, 'member', 'progress', path=room, body='完成核对').status_code == 303
    body = visit(c,'member',room).text
    assert 'shared-lemma' in body and '完成核对' in body and '&lt;script&gt;' in body
    assert 'shared-lemma' not in visit(c,'staff',SPACES).text
    assert post(c, 'peer', 'remove', path=room, handle='member').status_code == 403
    assert post(c, 'member', 'remove', path=room, csrf='peer').status_code == 403
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', room+'/check').status_code == 404
    assert post(c, 'peer', 'discuss', path=room, body='补充').status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c,'member',room).status_code == 404


def test_group_visibility_after_block_and_departure(editions):
    c, out = editions
    befriend(c)
    befriend(c,'reviewer')
    room = post(c,'member','create',path=SPACES,uid='a',title='研讨').headers['location']
    for person in ['peer','reviewer']:
        assert post(c, 'member', 'invite', person, path=room).status_code == 303
        assert post(c, person, 'join', path=room).status_code == 303
    assert post(c,'peer','leave',path=room).status_code == 303
    assert visit(c,'peer',room).status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES ('reviewer','member')")
    assert visit(c,'reviewer',room).status_code == 404
    assert post(c,'member','dissolve',path=room).status_code == 303
    assert visit(c,'member',room).status_code == 404


def test_member_can_share_only_accessible_paper(editions, monkeypatch):
    from types import SimpleNamespace
    from site_app.trial_research_archive import document_ref
    c, _ = editions
    ref = document_ref('shared')
    path = '/papers/' + ref
    papers = [dict(ref=ref,title='Shared paper')]
    monkeypatch.setattr(c.app.state, 'trial_research_archive', SimpleNamespace(papers=lambda request: papers), raising=False)
    thread = post(c, 'member', 'start', path=DM+'/start', msgCsrf='member').headers['location']
    assert post(c,'member','send',path=thread+'/send',msgCsrf='member',body='读一下 '+path).status_code==303
    assert 'Shared paper' in visit(c,'peer',thread).text
    room = post(c,'member','create',path=SPACES,uid='a',title='读论文').headers['location']
    assert post(c,'member','paper',path=room,paper=ref,body='看摘要').status_code==303
    assert 'Shared paper' in visit(c,'member',room).text
    papers.clear()
    assert post(c,'member','paper',path=room,paper=ref,body='看摘要').status_code==404
    assert 'Shared paper' not in visit(c,'peer',thread).text
    assert 'Shared paper' not in visit(c,'member',room).text
