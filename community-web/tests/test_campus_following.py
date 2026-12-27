"""Campus following feed, management and visibility on an isolated trial."""
from contextlib import closing
import html
import re

from site_app.db import connect
from test_trial_corrections import editions

FEED = '/account/following'
LIST = FEED + '/list'


def seed(out):
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("""UPDATE users SET nickname='方同学', research_areas='["复分析"]' WHERE handle='peer'""")
        for i, slug in enumerate(('geometry', 'analysis', 'other')):
            db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,
                          visibility,topic_premod,reply_premod) VALUES(?,?,'学科',?,'讨论',?,'public',0,0)""",
                       (slug, slug, ('几何专题', '分析专题', '其他专题')[i], 880+i))
        for i, (slug, author, anonymous) in enumerate((
                ('geometry', 'peer', 0), ('geometry', 'peer', 1), ('analysis', 'peer', 0), ('other', 'staff', 0))):
            db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version,
                          published_at,last_public_activity_at) VALUES(?,?,?,?,'published','public',0,1,?,?)""",
                       (881+i, slug, f'讨论样本{i}', author, '2026-01-01', '2026-01-02'))
            db.execute("""INSERT INTO posts(id,topic_id,post_number,author_id,anonymous,source_markdown,
                          state,created_at,version) VALUES(?,?,1,?,?,'内容','published','2026-01-01',1)""",
                       (980+i, 881+i, author, anonymous))
        db.execute("INSERT INTO community_follows VALUES('member','geometry','2026-02-03')")
        db.execute("INSERT INTO user_follows VALUES('member','peer','2026-02-04')")
        db.execute("INSERT INTO bookmark_groups VALUES('member','default','默认','默认','2026-01-01')")
        db.execute("INSERT INTO topic_bookmarks VALUES('member',884,'default','2026-01-01')")


def test_campus_following_scopes_and_anonymous_topics(editions):
    client, out = editions
    seed(out)
    for url in (FEED, LIST):
        res = client.get(url, follow_redirects=False)
        assert res.status_code == 303 and 'no-store' in res.headers['cache-control']
    client.cookies.set('session', 'member')
    page = client.get(FEED)
    assert page.status_code == 200 and 'private, no-store' in page.headers['cache-control']
    assert page.text.count('讨论样本0') == 1 and '讨论样本2' in page.text and '讨论样本3' not in page.text
    assert 'href="/account/following/list"' in page.text
    anon = page.text.split('data-topic="882"')[1].split('</li>')[0]
    assert '匿名用户' in anon and '方同学' not in anon and '/users/' not in anon
    assert '讨论样本1' not in client.get(FEED + '?scope=author').text
    assert '讨论样本2' not in client.get(FEED + '?scope=community').text
    assert '讨论样本0' not in client.get(FEED + '?community=analysis').text
    saved = client.get(FEED + '?scope=saved&sort=saved').text
    assert '讨论样本3' in saved and '默认' in saved and '讨论样本0' not in saved
    assert client.get(FEED + '?scope=author&sort=saved').status_code == 422
    assert client.get('/api/v1/me/following-feed').json()['scope'] == 'community'


def test_private_list_filter_and_changes(editions):
    client, out = editions
    seed(out)
    client.cookies.set('session', 'member')
    page = client.get(LIST)
    assert page.status_code == 200 and page.headers['cache-control'] == 'private, no-store'
    assert '方同学' in page.text and '几何专题' in page.text and 'peer@example.invalid' not in page.text
    assert '方同学' not in client.get(LIST + '?scope=community').text
    assert '几何专题' not in client.get(LIST, params={'q': '复分析'}).text
    assert '方同学' in client.get(LIST, params={'q': '@PEER'}).text
    assert client.get(LIST + '?scope=bad').status_code == 422
    assert client.get(LIST, params={'q': 'x'*101}).status_code == 422
    form = dict(action='unfollow', kind='author', key='peer', csrf='member', scope='author')
    client.cookies.set('session', 'staff')
    assert '方同学' not in client.get(LIST).text
    assert client.post(LIST, data=form).status_code == 403
    client.cookies.set('session', 'member')
    for _ in range(2):
        res = client.post(LIST, data=form, follow_redirects=False)
        assert res.status_code == 303 and res.headers['location'] == LIST + '?scope=author'
    assert '方同学' not in client.get(LIST).text
    assert '讨论样本2' not in client.get(FEED).text
    assert client.post(LIST, data=dict(form, action='follow', key='member')).status_code == 422
    for _ in range(2):
        assert client.post(LIST, data=dict(form, action='follow', key='@peer')).text.count('方同学') >= 1
    assert client.get(LIST).text.count('data-follow-kind="author"') == 1
    assert client.post(LIST, data=dict(form, kind='community', key='geometry', scope='all')).status_code == 200
    assert '几何专题' not in client.get(LIST).text
    assert '讨论样本1' not in client.get(FEED).text


def test_scopes_recheck_visibility_and_bound_paging(editions):
    client, out = editions
    seed(out)
    client.cookies.set('session', 'member')
    with closing(connect(out / 'index.sqlite')) as db, db:
        for i in range(21):
            key = f'test-{i:02d}'
            db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,
                          visibility,topic_premod,reply_premod) VALUES(?,?,'学科',?,'讨论',?,'public',0,0)""",
                       (key, key, key, 1500+i))
            db.execute("INSERT INTO community_follows VALUES('member',?,'2026-01-01')", (key,))
    first = client.get(LIST).text
    link = html.unescape(re.search('href="([^"]+)" data-list-more', first).group(1))
    assert first.count('data-follow-kind=') == 20 and client.get(link).text.count('data-follow-kind=') == 3
    assert client.get(link.replace('scope=all','scope=author')).status_code == 409
    client.cookies.set('session', 'peer')
    assert client.get(link).status_code == 409
    client.cookies.set('session', 'member')
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks VALUES('peer','member')")
        db.execute("UPDATE communities SET visibility='private' WHERE slug='test-20'")
    assert 'test-20' not in client.get(link).text
    assert '方同学' not in client.get(LIST).text
    page = client.get(FEED).text
    assert '讨论样本1' in page and '讨论样本0' not in page and '讨论样本2' not in page
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute('DELETE FROM blocks')
        db.execute("UPDATE users SET closed=1 WHERE handle='peer'")
        db.execute("UPDATE communities SET visibility='private' WHERE slug='geometry'")
    assert '方同学' not in client.get(LIST).text and '几何专题' not in client.get(LIST).text
    assert '讨论样本' not in client.get(FEED).text
