"""P51 and P52 in isolated campus mode."""
from contextlib import closing

from site_app.db import connect
from test_trial_corrections import MARKER, action, editions, submit

NOTICES = '/account/notifications'
MAIL = '/account/messages'


def test_notification_targets_and_private_publication(editions):
    client, out = editions
    receipt = submit(client)
    case = '/staff/problem-corrections/' + receipt.split('/')[-1]
    with closing(connect(out / 'index.sqlite')) as db, db:
        for actor in ('member', 'peer'):
            db.execute("INSERT INTO problem_favorites VALUES (?,'a','2026-01-01')", (actor,))
    assert action(client, case, 'reviewer', 'take', 1).status_code == 303
    assert action(client, case, 'reviewer', 'propose', 2, base='1', title='题目新标题',
                  markdown=MARKER + '\n## 陈述\n已核对的数学内容').status_code == 303
    assert action(client, case, 'reviewer', 'approve', 3, base='1', proposal='2').status_code == 303
    client.cookies.set('session', 'peer')
    assert '题目新标题' not in client.get(NOTICES).text
    for _ in range(2):
        assert action(client, case, 'publisher', 'publish', 4, base='1', proposal='2', reply='仅给提交者').status_code == 303
    with closing(connect(out / 'index.sqlite')) as db:
        notices = dict(db.execute('SELECT user_id,id FROM notifications'))
        assert db.execute('SELECT count(*) FROM notifications').fetchone()[0] == 2
    assert set(notices) == {'member', 'peer'}
    for actor, target in [('member', receipt), ('peer', '/problems/a')]:
        client.cookies.set('session', actor)
        page = client.get(NOTICES + '?kind=problem&unread=1')
        assert '题目新标题' in page.text and '关联问题' in page.text
        assert '内部说明' not in page.text and '仅给提交者' not in page.text and '私下纠错内容' not in page.text
        assert '题目新标题' not in client.get(NOTICES + '?kind=mention').text
        read = NOTICES + '/' + notices[actor] + '/read'
        assert client.post(read, data={'csrf': 'staff'}).status_code == 403
        hop = client.post(read, data={'csrf': actor}, follow_redirects=False)
        assert hop.status_code == 303 and hop.headers['location'] == target
        assert '题目新标题' not in client.get(NOTICES + '?unread=1').text
    assert receipt not in client.get(NOTICES).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert '题目新标题' not in client.get(NOTICES).text


def test_campus_notifications_hide_withdrawn_topics_and_anonymous_senders(editions):
    client, out = editions
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET nickname='隐藏昵称' WHERE forum_user_id='peer'")
        db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod)
                      VALUES('box','box','专题','分析','试读',898,'public',0,0)""")
        db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version)
                      VALUES(898,'box','可见话题','member','published','public',0,1)""")
        db.execute("""INSERT INTO posts(id,topic_id,post_number,author_id,anonymous,source_markdown,state,created_at,version)
                      VALUES(991,898,2,'peer',1,'私密正文','published','2026-01-01',1)""")
        db.execute("""INSERT INTO notifications(id,user_id,body,topic_id,post_number,kind,created_at)
                      VALUES('reply','member','有人回复了你的主题。',898,2,'reply','2026-01-01')""")
    client.cookies.set('session', 'member')
    body = client.get(NOTICES + '?kind=reply').text
    assert '可见话题' in body and '匿名用户' in body and '隐藏昵称' not in body and '私密正文' not in body
    assert '可见话题' not in client.get(NOTICES + '?kind=problem').text
    hop = client.post(NOTICES + '/reply/read', data={'csrf': 'member'}, follow_redirects=False)
    assert hop.status_code == 303 and hop.headers['location'].endswith('#post-2')
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=898")
    assert '可见话题' not in client.get(NOTICES).text


def test_preview_read_receipts_thread_actions_and_scope(editions):
    client, out = editions
    def as_user(actor):
        client.cookies.set('session', actor)

    as_user('member')
    assert 'id="new-chat"' in client.get(MAIL).text
    made = client.post(MAIL + '/start', data={'handle': 'peer', 'msgCsrf': 'member'}, follow_redirects=False)
    assert made.status_code == 303
    thread = made.headers['location']
    form = {'body': '只在对话内可见 /problems/a <script>bad()</script>', 'msgCsrf': 'member'}
    assert client.post(thread + '/send', data=form, follow_redirects=False).status_code == 303
    assert '对方未读' in client.get(thread).text
    as_user('peer')
    page = client.get(MAIL)
    assert 'no-store' in page.headers['cache-control'] and '打开会话并标为已读' in page.text
    assert 'class="ib-question" href="/problems/a"' in page.text and '<script>bad()' not in page.text
    assert 'data-dm-report' in page.text and 'id="new-chat"' in client.get(MAIL + '?new=1').text
    assert '只在对话内可见' not in client.get(NOTICES).text
    as_user('member')
    assert '对方未读' in client.get(thread).text
    as_user('staff')
    assert '只在对话内可见' not in client.get(MAIL).text
    assert client.get(thread).status_code == 404
    as_user('peer')
    assert '只在对话内可见' in client.get(thread).text
    assert '打开会话并标为已读' not in client.get(MAIL).text
    assert client.post(thread + '/send', data=form).status_code == 403
    as_user('member')
    assert '对方已读' in client.get(thread).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        assert db.execute('SELECT count(*) FROM dm_messages').fetchone()[0] == 1
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert 'class="ib-question"' not in client.get(thread).text
    assert '会话已关闭' in client.post(thread + '/state', data={'msgCsrf': 'member', 'state': 'closed'}).text
    assert 'id="dm-compose"' not in client.get(thread).text
    client.post(thread + '/delete', data={'msgCsrf': 'member'})
    assert '只在对话内可见' not in client.get(MAIL).text
