"""P20 on a campus trial, including public disclosure and account boundaries."""
from contextlib import closing
import html
import re

from site_app.db import connect
from test_campus_following import seed
from test_trial_corrections import editions

HOME = '/users/peer'
FANS = HOME + '/followers'
SETTINGS = '/account/followers'


def test_public_works_are_signed_and_search_spans_pages(editions):
    client, out = editions
    seed(out)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE communities SET visibility='private' WHERE slug='analysis'")
        for i in range(24):
            db.execute("""INSERT INTO posts(id,topic_id,post_number,author_id,anonymous,source_markdown,
                          state,created_at,version) VALUES(?,881,?,'peer',?,'正文',?,'2026-01-01',1)""",
                       (1010+i, i+2, int(i == 1), 'pending' if i == 2 else 'published'))
    for path in (HOME, FANS, SETTINGS):
        assert client.get(path, follow_redirects=False).status_code == 303
    client.cookies.set('session', 'member')
    result = client.get(HOME)
    assert result.status_code == 200 and 'no-store' in result.headers['cache-control']
    page = result.text
    assert 'campus-profile.css' in page and '方同学' in page
    assert '取消关注用户' in page and '发私信' in page
    assert 'peer@example.invalid' not in page and '/account/following/list' not in page
    assert '<b>1</b>讨论' in page and '<b>22</b>回复' in page
    assert '讨论样本1' not in page and '讨论样本2' not in page
    assert 'data-profile-kind="topic"' in client.get(HOME + '?scope=topic&q=样本0').text
    assert '没有匹配的讨论' in client.get(HOME + '?scope=topic&q=样本1').text
    first = client.get(HOME, params={'scope': 'reply', 'q': '样本0'}).text
    link = html.unescape(re.search(r'href="([^"]+)">下一页', first).group(1))
    assert 'scope=reply' in link and 'q=' in link
    last = client.get(link).text
    assert first.count('data-profile-kind="reply"') == 20 and last.count('data-profile-kind="reply"') == 2
    assert 'data-profile-kind="topic"' not in last and '下一页' not in last
    assert 'postNumber=3#post-3' not in last and 'postNumber=4#post-4' not in last
    assert client.get(HOME + '?scope=hidden').status_code == 422
    assert client.get(HOME + '?q=' + 'a'*101).status_code == 422
    client.cookies.set('session', 'peer')
    own = client.get(HOME).text
    assert '编辑我的资料' in own and '/account/following/list' in own and SETTINGS in own
    assert '发私信' not in own and 'action="/users/peer/follow"' not in own


def test_disclosure_requires_owner_and_hides_total_when_disabled(editions):
    client, out = editions
    seed(out)
    client.cookies.set('session', 'peer')
    page = client.get(SETTINGS + '?message=伪造状态').text
    assert '粉丝名单未公开' in page and '伪造状态' not in page
    assert 'data-follower' not in page and FANS not in client.get(HOME).text
    assert client.post(SETTINGS, data={'public': '1', 'csrf': 'staff'}).status_code == 403
    assert client.get(FANS).status_code == 404
    enable = client.post(SETTINGS, data={'public': '1', 'csrf': 'peer'}, follow_redirects=False)
    assert enable.status_code == 303
    assert '已开启公开粉丝名单' in client.get(enable.headers['location']).text
    client.cookies.set('session', 'staff')
    assert '公开粉丝 1 人' in client.get(HOME).text
    public = client.get(FANS)
    assert public.status_code == 200 and 'no-store' in public.headers['cache-control']
    assert '共 1 人' in public.text and '@member' in public.text
    assert '2026-02-04' not in public.text and '关闭公开' not in public.text
    assert 'member@example.invalid' not in public.text and 'msgCsrf' not in public.text
    client.cookies.set('session', 'peer')
    assert client.post(SETTINGS, data={'public': '0', 'csrf': 'peer'}, follow_redirects=False).status_code == 303
    client.cookies.set('session', 'staff')
    denied = client.get(FANS + '?page=2')
    assert denied.status_code == 404 and '@member' not in denied.text and '共 1 人' not in denied.text
    assert FANS not in client.get(HOME).text


def test_follower_pages_filter_both_block_directions_and_closed_accounts(editions):
    client, out = editions
    seed(out)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO follower_disclosure VALUES('peer',1,'2026-02-01')")
        for i in range(24):
            name = f'person-{i:02}'
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,closed)
                          VALUES(?,?,?,'x',?,?)""", (name, name, name + '@example.invalid', name, int(i==2)))
            db.execute("INSERT INTO user_follows VALUES(?,'peer','2026-03-01')", (name,))
        db.execute("INSERT INTO blocks VALUES ('peer','person-00')")
        db.execute("INSERT INTO blocks VALUES ('person-01','peer')")
    client.cookies.set('session', 'peer')
    for path in (FANS, SETTINGS):
        first = client.get(path).text
        last = client.get(path + '?page=2').text
        assert '共 22 人' in first and first.count('data-follower') == 20
        assert '上一页' in last and last.count('data-follower') == 2
        for name in ('person-00', 'person-01', 'person-02'):
            assert name not in first + last
        assert client.get(path + '?page=3').status_code == 404
        assert client.get(path + '?page=invalid').status_code == 422
    assert '公开粉丝 22 人' in client.get(HOME).text
