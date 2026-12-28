"""Campus topic directory and member-only community links, on disposable data."""
from contextlib import closing
from html import unescape
import re

import pytest

from site_app.db import connect
from test_campus_discussions import seed_threads
from test_trial_corrections import editions


def seed_directory(out):
    seed_threads(out)
    with closing(connect(out / 'index.sqlite')) as db, db:
        row = db.execute("SELECT * FROM communities WHERE visibility='public' LIMIT 1").fetchone()
        db.execute("UPDATE communities SET name='数论', description='解析数论、代数数论、算术几何。' WHERE id=?", (row['id'],))
        for n, (slug, name, description) in enumerate([
            ('homology', '同调与同伦', '同调代数、谱序列、范畴论基础。'),
            ('analysis', '分析与偏微分方程', '实分析、泛函分析、椭圆型方程。'),
            ('probability', '概率与统计', '随机过程、极限定理、统计推断。'),
            ('graphs', '组合与图论', '极值组合、随机图、算法图论。'),
            ('history', '数学史与教育', '人物、文献、课程与讲义。'),
            ('closed', '隐藏专题', '不可见内容。'),
        ]):
            db.execute("INSERT INTO communities VALUES (?,?,?,?,?,?,?,0,0,'[]')",
                       (slug, slug, row['group_name'], name, description, n + 100,
                        'private' if slug == 'closed' else 'public'))
        db.execute("UPDATE posts SET anonymous=1 WHERE topic_id=602")
        db.execute("UPDATE topics SET topic_kind='discussion' WHERE id < 620")
        db.execute("UPDATE topics SET title='我的待审主题' WHERE id=624")
        db.execute("INSERT INTO topic_research_contributions VALUES (621,'attempt')")
        return row['slug']


@pytest.fixture
def directory(editions):
    client, out = editions
    path = '/communities/' + seed_directory(out)
    client.cookies.set('session', 'member')
    return client, out, path


def ids(page):
    return [int(v) for v in re.findall('data-topic-id="([0-9]+)"', page.text)]


def test_cards_search_visibility_and_follow(directory):
    client, out, path = directory
    page = client.get('/communities')
    assert page.status_code == 200 and 'campus-communities.css' in page.text
    assert '共 6 个' in page.text and page.text.count('class="cc-card"') == 6
    assert '<strong>23</strong> 个主题' in page.text and '隐藏专题' not in page.text
    assert '找到 1 个' in client.get('/communities?q=算术几何').text
    assert '没有匹配的专题' in client.get('/communities?q=隐藏专题').text
    assert '这个专题还没有公开主题' in client.get('/communities/analysis').text
    assert client.get('/communities/closed').status_code == 404
    assert client.post(path+'/follow', data={'action': 'follow', 'csrf': 'member'}, follow_redirects=False).status_code == 303
    assert '取消关注专题' in client.get(path).text
    client.cookies.clear()
    for url in ('/communities', path):
        assert client.get(url, follow_redirects=False).status_code == 303


def test_owner_only_pending_and_masked_authors(directory):
    client, out, path = directory
    pending = client.get(path + '?status=pending')
    assert ids(pending) == [624] and 'no-store' in pending.headers['cache-control']
    assert '/account/topics/624/history' in pending.text and '/discussions/624' not in pending.text
    assert '我的待审主题' in client.get('/account/topics/624/history').text
    assert ids(client.get(path+'?kind=proof_attempt&researchContributionKind=attempt')) == [621]
    assert 624 in ids(client.get(path+'?kind=proof_attempt'))
    assert 624 not in ids(client.get(path+'?kind=proof_attempt&status=published'))
    assert '我的待审主题' not in client.get('/api/v1'+path+'?kind=proof_attempt').text
    client.cookies.set('session', 'peer')
    first = client.get(path)
    anon = first.text.split('data-topic-id="602"', 1)[1].split('data-topic-id="603"', 1)[0]
    assert '匿名用户' in anon and '林安' not in anon and '举报首楼' in anon and '屏蔽' not in anon
    assert '我的待审主题' not in client.get(path+'?kind=proof_attempt').text
    assert not ids(client.get(path+'?status=pending'))
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE posts SET author_id='peer' WHERE topic_id=624")
    for actor in ('member', 'peer'):
        client.cookies.set('session', actor)
        assert not ids(client.get(path+'?status=pending'))


def test_public_floors_sort_pins_and_private_snapshots(directory):
    client, out, path = directory
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE communities SET pinned_topic_ids='[603,603,624]' WHERE slug=?", (path.split('/')[-1],))
        db.execute("UPDATE topics SET published_at='2099-01-01T00:00:00Z',reply_count=500 WHERE id=604")
    assert ids(client.get(path+'?sort=new'))[:2] == [603, 604]
    first = client.get(path+'?sort=floors')
    assert ids(first)[:2] == [603, 601] and len(ids(first)) == 11
    assert '26<span class="ct-unit">' in first.text and '置顶' in first.text
    link = unescape(re.search('href="([^"]+)" aria-label="下一页"', first.text)[1])
    second = client.get(link)
    assert not set(ids(first)).intersection(ids(second)) and len(ids(second)) == 10
    back = unescape(re.search('href="([^"]+)" aria-label="上一页"', second.text)[1])
    assert ids(client.get(back)) == ids(first)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (ids(second)[0],))
    assert ids(second)[0] not in ids(client.get(link))
    client.cookies.set('session', 'peer')
    assert client.get(link).status_code == 409
    stale = client.get(path+'?cursor=expired&kind=discussion')
    assert stale.status_code == 409 and '刷新列表' in stale.text and 'kind=discussion' in stale.text
    for param in ('size=0', 'sort=popular', 'kind=x', 'researchContributionKind=x', 'status=private'):
        assert client.get(path+'?'+param).status_code == 422
