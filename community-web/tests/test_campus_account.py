"""Campus UI only. The test fixture creates an isolated synthetic trial."""
from contextlib import closing

from site_app.db import connect
from test_trial_corrections import editions


PAGES = {
    '/account': 'overview', '/account/profile': 'profile', '/account/avatar': 'profile',
    '/account/security': 'security', '/account/appearance': 'appearance',
    '/account/notifications': 'notifications', '/account/messages': 'notifications',
    '/account/posts': 'posts', '/account/reports': 'reports', '/account/corrections': 'corrections',
    '/account/problem-corrections': 'corrections', '/account/reputation': 'reputation',
    '/account/blocks': 'security', '/account/closure': 'security',
}


def test_member_pages_are_private_and_use_trial_guard(editions):
    client, out = editions
    for path in PAGES:
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303 and response.headers['location'].startswith('/login?next=')
        assert 'no-store' in response.headers['cache-control']
    client.cookies.set('session', 'member')
    for path, section in PAGES.items():
        response = client.get(path)
        assert response.status_code == 200, path
        assert f'data-account-page="{section}"' in response.text, path
        assert 'data-research-owner="member"' in response.text
        assert 'data-viewer-handle="member"' in response.text
        assert 'no-store' in response.headers['cache-control']
        assert 'peer@example.invalid' not in response.text
        assert '/staff/traffic' not in response.text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='member'")
    for path in PAGES:
        assert client.get(path).status_code == 403


def test_overview_counts_are_scoped_and_staff_links_are_restricted(editions):
    client, out = editions
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod)
                      VALUES('test','test','test','test','test',881,'public',0,0)""")
        db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version)
                      VALUES(881,'test','pending topic','member','pending','public',0,1)""")
        for number, author in [(1, 'member'), (2, 'member'), (3, 'peer')]:
            db.execute("""INSERT INTO posts(id,topic_id,post_number,author_id,source_markdown,state,created_at,version)
                          VALUES(?,881,?,?,'private draft','pending','2026-01-01',1)""", (890+number, number, author))
        db.execute("""INSERT INTO post_corrections(post_id,author_id,source_markdown,reason,expected_version,state,created_at)
                      VALUES(892,'member','secret','private',1,'pending','2026-01-01')""")
    client.cookies.set('session', 'member')
    html = client.get('/account').text
    assert '1 个主题 · 1 条回复' in html and '楼层更正 · 1 条待处理' in html
    assert 'private draft' in client.get('/account/posts?state=pending').text
    assert 'private draft' not in client.get('/account/posts?state=published').text
    assert 'secret' in client.get('/account/corrections?state=pending').text
    assert 'secret' not in client.get('/account/corrections?state=returned').text
    assert 'private draft' not in html and 'member@example.invalid' not in html
    client.cookies.set('session', 'peer')
    html = client.get('/account').text
    assert '0 个主题 · 1 条回复' in html and '楼层更正 · 0 条待处理' in html
    client.cookies.set('session', 'staff')
    assert 'href="/staff/traffic"' in client.get('/account').text


def test_profile_and_message_preferences_retain_form_protections(editions):
    client, out = editions
    client.cookies.set('session', 'member')
    profile = client.get('/account/profile').text
    assert 'member@example.invalid' in profile and 'name="campusBadgeVisible"' not in profile
    data = dict(nickname='测试昵称', researchAreas='分析, 几何', bio='<script>no()</script>', campusBadgeVisible='on')
    assert client.post('/account/profile', data=dict(data, profileCsrf='peer')).status_code == 403
    assert '测试昵称' not in client.get('/account').text
    invalid = client.post('/account/profile', data=dict(data, nickname=' ', profileCsrf='member'))
    assert invalid.status_code == 422 and '昵称不能为空' in invalid.text and 'campus-account.css' in invalid.text
    saved = client.post('/account/profile', data=dict(data, profileCsrf='member'), follow_redirects=False)
    assert saved.status_code == 303 and saved.headers['location'] == '/users/member'
    assert '测试昵称' in client.get('/account').text
    assert '&lt;script&gt;no()&lt;/script&gt;' in client.get('/account/profile').text
    assert 'member@example.invalid' not in client.get('/users/member').text
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute("SELECT campus_badge_visible FROM users WHERE handle='member'").fetchone()[0] == 0
    path = '/account/messages/prefs'
    assert client.post(path, data=dict(msgCsrf='peer', receivePolicy='none')).status_code == 403
    saved = client.post(path, data=dict(msgCsrf='member', receivePolicy='none'), follow_redirects=False)
    assert saved.status_code == 303 and saved.headers['location'] == '/account/messages'
    assert 'value="none" checked' in client.get('/account/notifications?unread=1').text
    client.cookies.set('session', 'peer')
    assert 'value="none" checked' not in client.get('/account/notifications').text
    assert '测试昵称' not in client.get('/account').text


def test_read_all_preserves_invisible_and_other_accounts_notifications(editions):
    client, out = editions
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.executemany("""INSERT INTO notifications(id,user_id,body,kind,created_at)
                          VALUES(?,?,'notice',?,'2026-01-01')""",
                       [('visible', 'member', 'system'), ('hidden', 'member', 'reply'), ('other', 'peer', 'system')])
    client.cookies.set('session', 'member')
    page = '/account/notifications'
    action = page + '/read-all'
    assert action in client.get(page).text
    assert client.post(action, data={'csrf': 'peer'}).status_code == 403
    assert action in client.get(page).text
    result = client.post(action, data={'csrf': 'member'}, follow_redirects=False)
    assert result.status_code == 303 and result.headers['location'] == page
    assert action not in client.get(page).text
    with closing(connect(out / 'index.sqlite')) as db:
        assert [r[0] for r in db.execute('SELECT id FROM notifications WHERE read_at IS NOT NULL')] == ['visible']
