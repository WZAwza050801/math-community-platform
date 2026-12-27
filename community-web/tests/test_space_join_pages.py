"""Access and lifecycle of campus QR invitations."""
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

from site_app.db import connect
from site_app.pilot_mail import password_hash
from test_campus_sharing import SHARE, issue
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_trial_corrections import editions


def test_scanned_login_returns_to_private_friend_step(editions):
    c, out = editions
    rid = create_space(c).split('/')[-1]
    link = issue(c, SHARE + 'room/' + rid)
    c.cookies.clear()
    location = urlsplit(c.get(link, follow_redirects=False).headers['location'])
    assert location.path == '/login' and parse_qs(location.query)['next'] == [link]
    secret = 'sample-verified-2026'
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET password_hash=? WHERE handle='peer'", (password_hash(secret),))
    login = c.post('/login', data=dict(email='peer@example.invalid', password=secret, next=link),
                   follow_redirects=False)
    assert login.status_code == 303 and login.headers['location'] == link
    page = c.get(link)
    assert 'data-join-state="friend"' in page.text and 'requests?handle=member#add-friend' in page.text
    assert all(v not in page.text for v in ('几何读书会', rid, 'value="apply"'))
    assert 'no-store' in page.headers['cache-control']


def test_owner_and_member_views_and_direct_invitation(editions):
    c, _ = editions
    befriend(c)
    room = create_space(c)
    board = SHARE + 'board/' + room.split('/')[-1]
    owner = visit(c, 'member', board).text
    assert '分享与邀请' in owner and '生成邀请二维码' in owner and 'data-qr=' not in owner
    link = issue(c, board)
    owner = visit(c, 'member', board).text
    assert 'data-qr-save' in owner and '复制邀请链接' in owner and '复制成员链接' in owner
    assert room + '/board' in owner and room + '/invite' in owner
    assert 'data-join-state="apply"' in visit(c, 'peer', link).text
    assert post(c, 'member', 'invite', path=room).status_code == 303
    invited = visit(c, 'peer', link)
    assert 'data-join-state="invited"' in invited.text and 'value="apply"' not in invited.text
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert 'data-join-state="joined"' in visit(c, 'peer', link).text
    member = visit(c, 'peer', board).text
    assert '发送私信' in member and '成员链接' in member
    assert all(v not in member for v in (link, 'id="requests"', 'value="issue"', 'data-qr='))


def test_stale_owner_and_new_arrivals_protected(editions):
    c, _ = editions
    room = create_space(c)
    path = SHARE + 'room/' + room.split('/')[-1]
    befriend(c)
    link = issue(c, path)
    code = link.split('/')[-1]
    assert post(c, 'member', 'issue', path=path, previous='').status_code == 409
    assert post(c, 'peer', 'apply', path=link).status_code == 303
    for action in ('issue', 'revoke'):
        assert post(c, 'member', action, path=path, previous=code, code=code, reviewed='').status_code == 409
    assert 'data-join-state="pending"' in visit(c, 'peer', link).text
    owner = visit(c, 'member', path)
    assert 'name="reviewed" value="peer"' in owner.text and '同意加入' in owner.text
    assert post(c, 'member', 'issue', path=path, previous=code, reviewed='peer').status_code == 303
    expired = visit(c, 'peer', link)
    assert expired.status_code == 404 and 'no-store' in expired.headers['cache-control']
    assert 'data-join-state="unavailable"' in expired.text
    assert all(v not in expired.text for v in ('几何读书会', room, '@member', 'value="apply"'))
    assert visit(c, 'peer', room).status_code == 404
