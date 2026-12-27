"""Campus friendship views, request directions, notification links and privacy."""
from contextlib import closing
import re

from site_app.db import connect
from test_campus_social import FRIENDS, befriend, post, visit
from test_trial_corrections import editions

REQUESTS = FRIENDS + '/requests'
SENT = REQUESTS + '?scope=sent'
NOTICES = '/account/notifications'


def test_application_entry_and_notification_destination(editions):
    c, out = editions
    assert c.get(REQUESTS, follow_redirects=False).status_code == 303
    link = visit(c, 'member', FRIENDS + '?handle=%40Peer')
    assert link.headers['location'] == REQUESTS + '?handle=peer'
    form = visit(c, 'member', link.headers['location'])
    assert 'name="handle" value="peer"' in form.text and 'name="action" value="request"' in form.text
    assert 'no-store' in form.headers['cache-control']
    assert 'data-request=' not in visit(c, 'peer', REQUESTS).text
    assert post(c, 'member', 'request').headers['location'] == SENT
    assert 'data-request="peer"' not in visit(c, 'member', REQUESTS).text
    sent = visit(c, 'member', REQUESTS + '?handle=peer').text
    assert '等待对方确认' in sent and '撤回' in sent and '同意申请' not in sent
    inbox = visit(c, 'peer', NOTICES).text
    assert '处理好友申请' in inbox
    with closing(connect(out / 'index.sqlite')) as db, db:
        row = db.execute("SELECT id FROM notifications WHERE user_id='peer' AND event_key LIKE 'friend:%'").fetchone()
        db.execute("UPDATE notifications SET event_key='friend:old' WHERE id=?", (row['id'],))
    read = NOTICES + '/' + row['id'] + '/read'
    assert post(c, 'staff', 'read', path=read).status_code == 404
    assert post(c, 'peer', 'read', path=read).headers['location'] == REQUESTS
    assert 'data-request="member"' in visit(c, 'peer', REQUESTS).text
    assert 'data-request="member"' not in visit(c, 'staff', REQUESTS).text
    assert post(c, 'staff', 'accept', 'member').status_code == 409
    assert post(c, 'peer', 'accept', 'member', csrf='member').status_code == 403
    result = post(c, 'peer', 'accept', 'member')
    assert result.headers['location'] == FRIENDS + '?handle=member'
    assert 'data-peer="member"' in visit(c, 'peer', result.headers['location']).text
    assert 'data-request=' not in visit(c, 'member', SENT).text
    assert '查看我的好友' in visit(c, 'member', NOTICES).text


def test_filter_personal_notes_and_removed_pending_rows(editions):
    c, _ = editions
    befriend(c)
    befriend(c, 'reviewer')
    assert post(c, 'member', 'label', alias='私有姓名', circle='几何 & 分析').status_code == 303
    own = visit(c, 'member').text
    assert '私有姓名' in own and '几何 &amp; 分析' in own
    group = c.get(FRIENDS, params={'circle': '几何 & 分析'}).text
    assert 'data-peer="peer"' in group and 'data-peer="reviewer"' not in group
    assert '私有姓名' not in visit(c, 'peer').text
    assert '私有姓名' not in visit(c, 'member', REQUESTS).text
    assert visit(c, 'member', REQUESTS + '?handle=peer').headers['location'] == FRIENDS + '?handle=peer'
    assert post(c, 'member', 'request', 'publisher').status_code == 303
    assert post(c, 'publisher', 'decline', 'member').headers['location'] == REQUESTS
    assert 'data-request=' not in visit(c, 'member', SENT).text
    assert post(c, 'member', 'request', 'publisher').status_code == 303
    assert post(c, 'member', 'cancel', 'publisher').headers['location'] == SENT
    assert post(c, 'publisher', 'accept', 'member').status_code == 409
    assert 'data-request=' not in visit(c, 'publisher', REQUESTS).text
    assert post(c, 'peer', 'remove', 'member').status_code == 303
    assert '私有姓名' not in visit(c, 'member').text


def test_request_paging_and_visibility(editions):
    c, out = editions
    with closing(connect(out / 'index.sqlite')) as db, db:
        for i in range(23):
            name = 'applicant-%02d' % i
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                          VALUES(?,?,?,'x',?,1)""", (name, name, name + '@example.invalid', name))
            db.execute("INSERT INTO campus_friends(sender,recipient,sent_at) VALUES(?,'member','2026-12-26')",
                       (name,))
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('member','applicant-01')")
        db.execute("UPDATE users SET closed=1 WHERE handle='applicant-02'")
    assert visit(c, 'member').text.count('data-request=') == 2
    first = visit(c, 'member', REQUESTS).text
    last = visit(c, 'member', REQUESTS + '?page=2').text
    assert len(re.findall('data-request=', first)) == 20 and last.count('data-request=') == 1
    assert 'applicant-01' not in first + last and 'applicant-02' not in first + last
    assert 'data-request="applicant-00"' in visit(c, 'member', REQUESTS + '?handle=applicant-00').text
    assert 'applicant-00' not in visit(c, 'peer', REQUESTS + '?page=2').text
    assert visit(c, 'member', REQUESTS + '?page=0').status_code == 422
    assert visit(c, 'member', REQUESTS + '?scope=past').status_code == 422
