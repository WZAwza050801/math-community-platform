"""Share through existing campus policies and never grant access on a GET."""
from contextlib import closing
import re

from site_app.db import connect
from site_app.trial_research_archive import document_ref
from test_campus_discussions import seed_threads
from test_campus_social import DM, befriend, post, visit
from test_campus_spaces import create_space
from test_trial_corrections import editions
from test_trial_research_archive import archive_reading

SHARE = '/account/share/'
PROBLEM = SHARE + 'problem/a'


def issue(c, page):
    response = post(c, 'member', 'issue', path=page)
    assert response.status_code == 303, response.text[:200]
    return re.search(r'/account/join/[a-f0-9]{32}', visit(c, 'member', page).text)[0]


def test_only_released_content_and_fixed_origin(editions):
    c, _ = editions
    assert c.get(PROBLEM, follow_redirects=False).status_code == 303
    assert PROBLEM in visit(c, 'member', '/problems/a').text
    page = visit(c, 'member', PROBLEM)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'https://trial.example.invalid/problems/a' in page.text
    assert '数学内容' in page.text and '待核对' in page.text and '下载题卡' in page.text
    for path in ('problem/b', 'site/foo', 'paper/invalid', 'discussion/0', 'discussion/1e100'):
        assert visit(c, 'member', SHARE + path).status_code == 404
    assert post(c, 'member', 'friend', path=PROBLEM, csrf='peer').status_code == 403
    assert post(c, 'member', 'friend', path=PROBLEM).status_code == 403
    assert post(c, 'member', 'issue', path=PROBLEM).status_code == 403


def test_friend_delivery_reuses_policy_and_canonical_target(editions):
    c, out = editions
    befriend(c)
    sent = post(c, 'member', 'friend', path=PROBLEM, note='一起验算', href='https://other.invalid')
    assert sent.status_code == 303
    page = visit(c, 'peer', sent.headers['location']).text
    assert '一起验算' in page and 'other.invalid' not in page
    assert 'data-shared-link href="/problems/a"' in page
    assert post(c, 'peer', 'prefs', path=DM+'/prefs', msgCsrf='peer', receivePolicy='none').status_code == 303
    assert post(c, 'member', 'friend', path=PROBLEM).status_code == 403
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','member')")
        assert db.execute('SELECT count(*) FROM dm_messages').fetchone()[0] == 1
    assert post(c, 'member', 'friend', path=PROBLEM).status_code == 403


def test_source_and_destination_require_membership(editions):
    c, _ = editions
    room = create_space(c)
    rid = room.split('/')[-1]
    board = SHARE + 'board/' + rid
    befriend(c)
    assert board in visit(c, 'member', room+'/board').text
    assert visit(c, 'peer', board).status_code == 404
    assert post(c, 'peer', 'space', path=PROBLEM, dest=rid).status_code == 404
    assert post(c, 'member', 'friend', path=board).status_code == 403
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert post(c, 'peer', 'space', path=PROBLEM, dest=rid).status_code == 404
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert post(c, 'peer', 'space', path=PROBLEM, dest=rid, note='a'*501).status_code == 422
    assert post(c, 'peer', 'space', path=PROBLEM, dest=rid, note='讨论条件').status_code == 303
    page = visit(c, 'member', room).text
    assert '讨论条件' in page and 'data-shared-link href="/problems/a"' in page
    sent = post(c, 'member', 'friend', path=board)
    assert sent.status_code == 303
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', room+'/board').status_code == 404
    assert '几何读书会' not in visit(c, 'peer', sent.headers['location']).text
    assert post(c, 'peer', 'friend', 'member', path=board).status_code == 404


def test_scan_apply_review_and_revocation(editions):
    c, _ = editions
    room = create_space(c)
    page = SHARE + 'room/' + room.split('/')[-1]
    assert page in visit(c, 'member', room).text
    invite = issue(c, page)
    c.cookies.clear()
    assert c.get(invite, follow_redirects=False).status_code == 303
    assert post(c, 'peer', 'apply', path=invite).status_code == 403
    befriend(c)
    assert post(c, 'member', 'note', path=room, revision=0, body='成员机密').status_code == 303
    scan = visit(c, 'peer', invite)
    assert '申请加入' in scan.text and '成员机密' not in scan.text
    assert visit(c, 'peer', room).status_code == 404
    assert post(c, 'peer', 'apply', path=invite, csrf='member').status_code == 403
    assert post(c, 'peer', 'apply', path=invite).status_code == 303
    assert post(c, 'peer', 'apply', path=invite).status_code == 409
    assert visit(c, 'peer', room).status_code == 404
    notifications = visit(c, 'member', '/account/notifications').text
    notice = next(row for row in notifications.split('</li>') if '审核加入申请' in row)
    read = re.search(r'action="(/account/notifications/[^/"]+/read)"', notice)[1]
    assert post(c, 'member', 'read', path=read).headers['location'] == page+'#invite'
    assert post(c, 'member', 'approve', path=page, code=invite.split('/')[-1]).status_code == 303
    assert '成员机密' in visit(c, 'peer', room).text
    assert post(c, 'peer', 'issue', path=page).status_code == 403
    assert invite not in visit(c, 'peer', page).text
    assert post(c, 'member', 'revoke', path=page, code=invite.split('/')[-1]).status_code == 303
    assert visit(c, 'peer', invite).status_code == 404
    assert visit(c, 'peer', room).status_code == 200


def test_stale_invite_does_not_grant_membership(editions):
    c, out = editions
    befriend(c)
    room = create_space(c)
    page = SHARE + 'room/' + room.split('/')[-1]
    invite = issue(c, page)
    assert post(c, 'peer', 'apply', path=invite).status_code == 303
    fresh = issue(c, page)
    assert invite != fresh and visit(c, 'peer', invite).status_code == 404
    assert post(c, 'member', 'approve', path=page, code=invite.split('/')[-1]).status_code == 409
    assert post(c, 'peer', 'apply', path=fresh).status_code == 303
    assert post(c, 'member', 'reject', path=page, code=fresh.split('/')[-1]).status_code == 303
    assert post(c, 'member', 'approve', path=page, code=fresh.split('/')[-1]).status_code == 409
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute('UPDATE space_share_invites SET expires=0')
    assert post(c, 'peer', 'apply', path=fresh).status_code == 404
    assert visit(c, 'peer', room).status_code == 404


def test_discussion_visibility(editions):
    c, out = editions
    seed_threads(out)
    path = SHARE+'discussion/601'
    assert path in visit(c, 'peer', '/discussions/601').text
    assert '紧性假设' in visit(c, 'peer', path).text
    assert visit(c, 'peer', SHARE+'discussion/624').status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET state='pending' WHERE id=601")
    assert post(c, 'peer', 'friend', 'member', path=path).status_code == 404


def test_paper_reader_share(archive_reading):
    c, _, _ = archive_reading
    ref = document_ref('shared')
    path = SHARE+'paper/'+ref
    assert path in c.get('/papers/'+ref).text
    assert 'Shared Paper' in c.get(path).text


def test_unfriend_and_block_invalidate_application(editions):
    c, out = editions
    room = create_space(c)
    page = SHARE + 'room/' + room.split('/')[-1]
    invite = issue(c, page)
    befriend(c)
    assert post(c, 'peer', 'apply', path=invite).status_code == 303
    assert post(c, 'member', 'remove').status_code == 303
    befriend(c)
    assert post(c, 'member', 'approve', path=page, code=invite.split('/')[-1]).status_code == 409
    assert post(c, 'peer', 'apply', path=invite).status_code == 303
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','member')")
        assert db.execute('SELECT count(*) FROM space_join_requests').fetchone()[0] == 0
    assert visit(c, 'peer', invite).status_code == 404
    assert visit(c, 'peer', room).status_code == 404


def test_shared_link_never_trusts_external_or_invite_paths():
    from site_app.campus_inbox import shared_link
    for path in ('//outside.invalid', '/account/join/'+'a'*32, '/problems/a?redirect=1',
                 '/papers/../login', '/account/spaces/'+'1'*24+'/remove'):
        assert not shared_link('分享了数学题目\n'+path+'\n内容')
