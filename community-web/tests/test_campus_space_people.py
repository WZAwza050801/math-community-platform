"""Campus space roster, owner-only invitations and consent across stale tabs."""
from contextlib import closing
import re

from site_app.db import connect
from test_campus_social import SPACES, befriend, post, visit
from test_campus_spaces import create_space
from test_trial_corrections import editions

INVITES = SPACES + '/invitations'


def test_member_directory_and_owner_picker_are_scope_bound(editions):
    c, out = editions
    assert c.get(INVITES, follow_redirects=False).status_code == 303
    room = create_space(c)
    members, picker = room + '/members', room + '/invite'
    pending = members + '?scope=pending'
    befriend(c)
    befriend(c, 'reviewer')
    post(c, 'member', 'label', alias='本人备注', circle='私有分组')
    assert members in visit(c, 'member', room).text and INVITES in visit(c, 'member', SPACES).text
    page = visit(c, 'member', picker)
    assert '本人备注' in page.text and '私有分组' in page.text and 'no-store' in page.headers['cache-control']
    assert 'data-peer="staff"' not in page.text and 'data-peer="peer"' in page.text
    assert post(c, 'member', 'invite', 'staff', path=room).status_code == 403
    assert post(c, 'member', 'invite', path=room, panel='invite').headers['location'] == picker
    assert 'data-peer="peer"' not in visit(c, 'member', picker).text
    assert 'data-peer="peer"' in visit(c, 'member', pending).text
    for path in [members, picker, pending]:
        assert visit(c, 'staff', path).status_code == visit(c, 'peer', path).status_code == 404
    assert post(c, 'peer', 'join', path=room, panel='received').headers['location'] == room
    assert post(c, 'member', 'invite', 'reviewer', path=room).status_code == 303
    listing = visit(c, 'peer', members)
    assert 'no-store' in listing.headers['cache-control'] and 'value="leave"' in listing.text
    assert 'data-peer="member"' in listing.text and 'data-peer="peer"' in listing.text
    for private in ['value="remove"', 'value="invite"', 'reviewer', '本人备注', '私有分组']:
        assert private not in listing.text
    assert visit(c, 'peer', picker).status_code == visit(c, 'peer', pending).status_code == 403
    assert post(c, 'peer', 'withdraw', 'reviewer', path=room).status_code == 403
    assert visit(c, 'member', members + '?scope=bogus').status_code == 422
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    for path in [members, picker, pending]:
        assert visit(c, 'member', path).status_code == 404
    assert room not in visit(c, 'reviewer', INVITES).text
    assert room not in visit(c, 'member', INVITES + '?scope=sent').text


def test_invitation_notice_and_consent(editions):
    c, _ = editions
    befriend(c)
    room = create_space(c)
    sent = INVITES + '?scope=sent'
    post(c, 'member', 'note', path=room, body='内部笔记', revision=0)
    post(c, 'member', 'discuss', path=room, body='内部讨论')
    for _ in range(2):
        assert post(c, 'member', 'invite', path=room).status_code == 303
    assert room not in visit(c, 'member', INVITES).text
    assert room not in visit(c, 'staff', INVITES).text
    assert room not in visit(c, 'peer', sent).text
    assert 'value="withdraw"' in visit(c, 'member', sent).text
    assert visit(c, 'peer', INVITES + '?scope=invalid').status_code == 422
    invite = visit(c, 'peer', INVITES)
    assert 'no-store' in invite.headers['cache-control'] and invite.text.count('value="join"') == 1
    assert f'href="{room}"' not in invite.text and f'action="{room}"' in invite.text
    assert '内部笔记' not in invite.text and '内部讨论' not in invite.text
    notices = visit(c, 'peer', '/account/notifications').text
    assert notices.count('查看空间邀请') == 1
    # A friendship notice can appear first when both notifications share a timestamp.
    invite_form = next(form for form in re.findall(r'<form\b.*?</form>', notices, re.S)
                       if '查看空间邀请' in form)
    endpoint = re.search('action="(/account/notifications/[^"]+/read)"', invite_form)[1]
    assert post(c, 'peer', 'read', path=endpoint).headers['location'] == INVITES
    assert post(c, 'peer', 'decline', path=room, panel='received').headers['location'] == INVITES
    assert room not in visit(c, 'member', sent).text
    assert post(c, 'peer', 'join', path=room).status_code == 404
    post(c, 'member', 'invite', path=room)
    assert post(c, 'member', 'withdraw', path=room, panel='sent').headers['location'] == sent
    assert room not in visit(c, 'peer', INVITES).text


def test_stale_withdrawal_never_removes_a_member_or_the_reverse(editions):
    c, _ = editions
    befriend(c)
    room = create_space(c)
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert post(c, 'member', 'withdraw', path=room, csrf='peer').status_code == 403
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert post(c, 'member', 'withdraw', path=room, panel='sent').status_code == 409
    assert visit(c, 'peer', room + '/members').status_code == 200
    assert post(c, 'member', 'remove', path=room, panel='members').headers['location'] == room + '/members'
    assert visit(c, 'peer', room + '/members').status_code == 404
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert post(c, 'member', 'remove', path=room).status_code == 409
    assert room in visit(c, 'peer', INVITES).text
    assert post(c, 'member', 'withdraw', path=room, panel='pending').headers['location'] == room + '/members?scope=pending'
    assert post(c, 'member', 'invite', path=room, panel='https://example.invalid').headers['location'] == room
    assert post(c, 'member', 'remove').status_code == 303
    assert room not in visit(c, 'peer', INVITES).text
