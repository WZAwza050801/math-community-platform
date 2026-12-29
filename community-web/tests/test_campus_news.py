"""Campus news archive and article, with isolated released and unpublished data."""
from contextlib import closing
from datetime import datetime, timedelta
from html import unescape
import re

import pytest

from site_app.db import connect
from site_app.news_feed import Paper
from site_app.read_api import NEWS_TIMEZONE
from test_campus_discussions import seed_threads
from test_trial_corrections import editions


def seed_news(out):
    seed_threads(out)
    today = datetime.now(NEWS_TIMEZONE).date()
    titles = ['模形式与椭圆曲线的新进展', '素数分布的初等证明综述', '同调代数在表示论中的应用',
              '计算数论中的格基约化', '随机矩阵与零点分布的关系', '范畴论视角下的代数几何',
              '有界线性算子的谱', '傅里叶变换与卷积']
    body = r"""论文比较了两类零点计数的估计方法，并列出它们各自需要的假设。

## 要点

- 分别考察区间两端的误差。
- 记录使用筛法时的参数范围。
- 保留尚未得到证明的猜想。

对 $s>1$，先从下面的级数出发。

$$
\zeta(s)=\sum_{n=1}^{\infty}\frac{1}{n^s}
$$

完整推导和适用条件见原始来源。"""
    with closing(connect(out / 'index.sqlite')) as db, db:
        for i, title in enumerate(titles):
            on = today - timedelta(days=i // 2)
            stamp = f'{on}T0{8-i%2}:00:00Z'
            paper = Paper(f'2612.{10000+i}', title, ('合成作者',), 'NT' if i != 6 else 'AG', on)
            key, slug, _, summary, text, _, _, edition, _ = paper.news_values(on, stamp)
            if not i:
                key = slug = 'synthetic-news'
                summary = '这篇合成快讯介绍零点分布与误差估计的研究方法。'
                text = body
            db.execute("""INSERT INTO news(id,slug,title,summary,body,source_name,source_url,
                edition_on,byline,published_at,state,problem_uids,topic_id,post_number)
                VALUES(?,?,?,?,?,?,?,?,?,?,'published',?,?,?)""",
                (key, slug, title if i else '关于零点分布与误差估计的新方法', summary, text,
                 'arXiv' if i else '合成来源', 'https://example.invalid/paper', edition,
                 '自动收录' if i else '编辑 林安', stamp, '["a","unreleased"]' if i in (0, 2, 4) else '[]',
                 None if i else 601, None if i else 2))


@pytest.fixture
def reader(editions):
    client, out = editions
    seed_news(out)
    client.cookies.set('session', 'member')
    return client, out


def test_archive_filters_snapshot_and_visibility(reader):
    client, out = reader
    page = client.get('/news')
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'campus-news.css' in page.text and 'href="/account/news"' in page.text
    assert page.text.count('class="cn-title"') == 6 and 'href="/problems/a"' in page.text
    assert 'unreleased' not in page.text
    link = unescape(re.search(r'data-news-more href="([^"]+)"', page.text)[1])
    assert client.get(link + '&field=math.NT').status_code == 409
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE news SET state='withdrawn' WHERE id='arxiv-2612.10006'")
        db.execute("UPDATE news SET source_url='javascript:alert(1)' WHERE id='arxiv-2612.10001'")
    second = client.get(link)
    assert second.text.count('class="cn-title"') == 1 and '傅里叶变换' in second.text
    assert '有界线性算子' not in second.text and '素数分布' not in client.get('/news').text
    assert client.get('/news/arxiv-2612.10001').status_code == 404
    assert client.get('/news?field=math.NT&kind=papers').text.count('class="cn-title"') == 5
    assert '没有符合条件' in client.get('/news?field=math.AG').text
    assert client.get('/news?period=week').status_code == 200
    assert client.get('/news?kind=editor').text.count('class="cn-title"') == 1
    for bad in ('date=bad', 'period=invalid', 'field=invalid', 'kind=bad'):
        assert client.get('/news?' + bad).status_code == 422


def test_article_safety_and_current_associations(reader):
    client, out = reader
    path = '/news/synthetic-news'
    article = client.get(path + '?period=week&next=https://example.invalid/redirect')
    assert article.status_code == 200 and 'no-store' in article.headers['cache-control']
    assert 'href="/news?period=week"' in article.text and 'example.invalid/redirect' not in article.text
    assert 'href="https://example.invalid/paper"' in article.text
    assert 'href="/problems/a"' in article.text and 'unreleased' not in article.text
    assert 'href="/discussions/601?postNumber=2#post-2"' in article.text
    assert 'formula-inline' in article.text and '<h2>要点</h2>' in article.text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=601 AND post_number=2")
        db.execute("UPDATE news SET body='<script>unsafe()</script>' WHERE id='synthetic-news'")
        db.execute("UPDATE problems SET statement='unmatched' WHERE problem_uid='a'")
    article = client.get(path)
    assert '<script>unsafe()' not in article.text and '&lt;script&gt;' in article.text
    assert '相关讨论' not in article.text and 'href="/problems/a"' not in article.text
    assert 'href="/problems/a"' not in client.get('/news').text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE news SET state='withdrawn'")
    assert client.get(path).status_code == 404 and '还没有公开新闻' in client.get('/news').text
    client.cookies.clear()
    for url in ('/news', path):
        assert client.get(url, follow_redirects=False).status_code == 303


def test_order_date_and_linked_field_use_released_articles(reader):
    client, out = reader
    today = datetime.now(NEWS_TIMEZONE).date()
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE news SET edition_on='2020-01-01' WHERE slug='synthetic-news'")
        db.execute('CREATE TABLE IF NOT EXISTS trial_catalog_directions(uid TEXT,code TEXT)')
        db.execute("INSERT INTO trial_catalog_directions(uid,code) VALUES('a','42b20')")
    assert '/news/synthetic-news' in client.get('/news').text
    assert '/news/synthetic-news' not in client.get('/news?period=all').text
    assert '关于零点分布' in client.get('/news?date=2020-01-01&kind=editor').text
    assert '关于零点分布' not in client.get('/news?date=' + today.isoformat()).text
    assert client.get('/news?field=harmonic-analysis').text.count('class="cn-title"') == 3
    api = client.get('/api/v1/news').json()
    assert len(api['items']) == 8 and all('problemUids' not in item for item in api['items'])
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE problems SET statement='unmatched' WHERE problem_uid='a'")
    assert '没有符合条件' in client.get('/news?field=harmonic-analysis').text


def test_article_thread_lifecycle(reader):
    from site_app.news_threads import initialize
    from site_app.writes import _publish_news

    client, out = reader
    path = '/news/synthetic-news'
    with closing(connect(out / 'index.sqlite')) as db, db:
        initialize(db)
        initialize(db)
        assert db.execute('SELECT count(*) FROM news_threads').fetchone()[0] == 8
        topic = db.execute("SELECT topic_id FROM news_threads WHERE news_id='synthetic-news'").fetchone()[0]
        assert db.execute("SELECT topic_id FROM news WHERE id='synthetic-news'").fetchone()[0] == 601
    page = client.get(path)
    assert page.text.count('id="post-1"') == 1 and '1 楼 · 新闻正文' in page.text
    assert '相关讨论' in page.text and '发布评论' in page.text
    reply = f'/discussions/{topic}/reply'
    response = client.post(reply, data={'writeCsrf': 'member', 'intentId': 'news-comment-12345',
                                       'sourceMarkdown': '如何理解误差估计？'})
    assert response.status_code == 200 and 'id="post-2"' in response.text, response.text[-600:]
    client.cookies.set('session', 'peer')
    response = client.post(reply, data={'writeCsrf': 'peer', 'intentId': 'news-comment-23456',
                                        'postNumber': '2', 'excerpt': '如何理解误差估计？',
                                        'sourceMarkdown': '请参见第二节的证明。'})
    assert 'id="post-3"' in response.text
    assert '请参见第二节的证明。' in client.get(path).text
    client.cookies.set('session', 'member')
    assert '回复了你的新闻评论' in client.get('/account/notifications?kind=reply').text
    assert '2 条评论' in client.get('/news?kind=editor').text
    assert f'/discussions/{topic}?postNumber=3#post-3' in client.get('/news?kind=editor').text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET reply_locked_at='2026-12-28' WHERE id=?", (topic,))
    assert '发布评论' not in client.get(path).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        _publish_news(db, 'synthetic-news', {'expectedVersion': 1}, withdraw=True)
    assert client.get(path).status_code == 404
    assert client.get(f'/discussions/{topic}').status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE news SET body='修订稿正文' WHERE id='synthetic-news'")
        _publish_news(db, 'synthetic-news', {'expectedVersion': 2}, withdraw=False)
        assert db.execute('SELECT source_markdown FROM posts WHERE topic_id=? AND post_number=1',
                          (topic,)).fetchone()[0] == '修订稿正文'
    assert 'id="post-3"' in client.get(path).text and '发布评论' not in client.get(path).text


def test_news_activity_and_watched_notifications(reader):
    from site_app.news_threads import initialize
    from site_app.publication_notifications import emit_reply_notifications

    client, out = reader
    with closing(connect(out / 'index.sqlite')) as db, db:
        initialize(db)
        topic = db.execute("SELECT topic_id FROM news_threads WHERE news_id='synthetic-news'").fetchone()[0]
    listing = '/news?kind=editor'
    assert '0 条评论' in client.get(listing).text
    base = f'/discussions/{topic}'
    watch = base + '/news-watch'
    assert client.post(watch, data={'enabled': '1', 'csrf': 'bad'}).status_code == 403
    for _ in range(2):
        assert '取消关注评论' in client.post(watch, data={'enabled': '1', 'csrf': 'member'}).text
    client.cookies.set('session', 'peer')
    reply = dict(sourceMarkdown='在第二楼发言', writeCsrf='peer', intentId='watch-news-1234', anonymous='1')
    assert 'id="post-2"' in client.post(base + '/reply', data=reply).text
    client.cookies.set('session', 'member')
    page = client.get(listing).text
    assert '#comments' in page and '1 条评论' in page and '匿名用户' in page
    assert base + '?postNumber=2#post-2' in page and '在第二楼发言' not in page
    inbox = '/account/notifications'
    assert '评论了你关注的新闻' in client.get(inbox + '?kind=reply').text
    with closing(connect(out / 'index.sqlite')) as db, db:
        post = db.execute('SELECT id FROM posts WHERE topic_id=? AND post_number=2', (topic,)).fetchone()[0]
        assert emit_reply_notifications(db, post) == 0
        notice, = db.execute('SELECT id FROM notifications WHERE topic_id=?', (topic,)).fetchall()
    read = client.post(inbox + '/' + notice[0] + '/read', data={'csrf': 'member'}, follow_redirects=False)
    assert read.headers['location'].endswith('#post-2')
    assert '取消关注评论' not in client.post(watch, data={'enabled': '0', 'csrf': 'member'}).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE posts SET state='pending' WHERE id=?", (post,))
    assert '0 条评论' in client.get(listing).text and '最新回复' not in client.get(listing).text
    assert '评论了你关注的新闻' not in client.get(inbox).text


def test_news_toolbar_uses_first_floor_and_private_bookmarks(reader):
    from site_app.news_threads import initialize

    client, out = reader
    with closing(connect(out / 'index.sqlite')) as db, db:
        initialize(db)
        topic = db.execute("SELECT topic_id FROM news_threads WHERE news_id='synthetic-news'").fetchone()[0]
    archive, article = '/news?kind=editor', '/news/synthetic-news'
    like = f'/api/v1/discussions/{topic}/posts/1/like'
    save = f'/api/v1/me/bookmarks/{topic}'
    headers = {'x-csrf-token': 'member'}
    assert client.post(like, json={'desired': True}).status_code == 403
    assert client.put(save, json={}).status_code == 403
    for _ in range(2):
        assert client.post(like, json={'desired': True}, headers=headers).json()['likeCount'] == 1
        assert client.put(save, json={}, headers=headers).json()['saved']
    for path in (archive, article, f'/discussions/{topic}?window=1'):
        html = client.get(path).text
        assert f'data-news-topic="{topic}"' in html
        assert '已赞</span><b>1</b>' in html and '已收藏</span>' in html
        assert 'href="/account/share/news/synthetic-news"' in html
        assert 'data-news-copy href="/news/synthetic-news"' in html
    assert '关于零点分布' in client.get('/account/bookmarks').text
    assert client.get('/account/share/news/synthetic-news').status_code == 200
    from site_app.campus_inbox import shared_link
    assert client.get('/account/share/news/arxiv-2612.10001').status_code == 200
    assert shared_link('分享了数学新闻\n/news/arxiv-2612.10001\n标题') == '/news/arxiv-2612.10001'
    assert shared_link('分享了数学新闻\n/news/..\n标题') is None
    client.cookies.set('session', 'peer')
    html = client.get(archive).text
    assert '点赞</span><b>1</b>' in html and '已收藏</span>' not in html
    client.cookies.set('session', 'member')
    assert not client.delete(save, headers=headers).json()['saved']
    assert client.post(like, json={'desired': False}, headers=headers).json()['likeCount'] == 0
    assert '已收藏</span>' not in client.get(article).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=?", (topic,))
    assert 'data-news-topic' not in client.get(archive).text
    assert client.post(like, json={'desired': True}, headers=headers).status_code == 404
    assert client.put(save, json={}, headers=headers).status_code == 404


def test_news_discovery_rank_personal_and_visibility(reader):
    from site_app.news_threads import initialize

    client, out = reader
    with closing(connect(out / 'index.sqlite')) as db, db:
        initialize(db)
        db.execute("""UPDATE users SET research_areas='["math.AG"]' WHERE forum_user_id='member'""")
        topic = db.execute("SELECT topic_id FROM news_threads WHERE news_id='arxiv-2612.10007'").fetchone()[0]
    hot = '/news?period=hot'
    personal = '/news?period=personal'
    assert '暂按发布时间排列' in client.get(hot).text
    page = client.get(personal).text
    assert '匹配你的研究方向' in page and page.index('有界线性算子') < page.index('素数分布')
    more = unescape(re.search(r'data-news-more href="([^"]+)"', page)[1])
    assert 'period=personal' in more and client.get(more).text.count('class="cn-title"') == 2
    client.cookies.set('session', 'peer')
    assert client.get(more).status_code == 409
    assert '匹配你的研究方向' not in client.get(personal).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO likes(user_id,topic_id,post_number) VALUES('peer',?,1)", (topic,))
    assert '与你互动过的新闻相关' in client.get(personal).text
    page = client.get(hot).text
    assert page.index('傅里叶变换') < page.index('素数分布')
    assert '第 1 名' in page
    assert '傅里叶变换' not in client.get(hot + '&field=math.AG').text
    article = client.get('/news/arxiv-2612.10007?period=hot').text
    assert 'href="/news?period=hot"' in article
    related = article.split('aria-label="相关推荐"')[1].split('</aside>')[0]
    assert '数论' in related and '傅里叶变换' not in related
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE news SET state='withdrawn' WHERE id='arxiv-2612.10007'")
        db.execute("UPDATE news SET source_url='javascript:bad' WHERE id='arxiv-2612.10001'")
    for url in (hot, personal, '/news/arxiv-2612.10002'):
        page = client.get(url).text
        assert '傅里叶变换' not in page and '素数分布' not in page


def test_news_subscription_publish_read_withdraw_and_unfollow(reader):
    from site_app.news_threads import initialize
    from site_app.writes import _publish_news, _save_news

    client, out = reader
    url = '/account/news/subscriptions'
    inbox = '/account/notifications?kind=news'
    prefs = {'mode': 'replace', 'csrf': 'member', 'previous': '', 'field:math.NT': '1', 'field:math.AG': '1'}
    assert client.post(url, data={**prefs, 'csrf': 'wrong'}).status_code == 403
    assert client.post(url, data={**prefs, 'field:invalid': '1'}).status_code == 422
    assert '已关注 2 个' in client.post(url, data=prefs).text
    assert client.post(url, data=prefs).status_code == 409
    with closing(connect(out / 'index.sqlite')) as db, db:
        initialize(db)
        assert not db.execute("SELECT 1 FROM notifications WHERE kind='news'").fetchone()
        staff = db.execute("SELECT * FROM users WHERE forum_user_id='staff'").fetchone()
        article = dict(title='数论与代数几何专题', summary='学术报告', body='讨论相关结果',
                       sourceName='编辑', sourceUrl='https://example.invalid/nt')
        nid = _save_news(db, staff, article, None)['newsId']
        assert not db.execute("SELECT 1 FROM notifications WHERE kind='news'").fetchone()
        _publish_news(db, nid, {'expectedVersion': 1}, withdraw=False)
        initialize(db)
        _publish_news(db, nid, {'expectedVersion': 2}, withdraw=False)
        alert, = db.execute("SELECT * FROM notifications WHERE kind='news'").fetchall()
        assert alert['user_id'] == 'member'
    assert article['title'] in client.get(inbox).text
    resp = client.post('/account/notifications/' + alert['id'] + '/read',
                       data={'csrf': 'member'}, follow_redirects=False)
    assert resp.headers['location'] == '/news/' + nid
    assert article['title'] not in client.get(inbox + '&unread=1').text
    assert '已关注 数论' in client.get('/news/' + nid).text
    client.cookies.set('session', 'peer')
    assert article['title'] not in client.get(inbox).text and '已关注 0 个' in client.get('/news').text
    client.cookies.set('session', 'member')
    assert '订阅已保存' in client.post(url, data={'mode':'replace','previous':'math.AG,math.NT','csrf':'member'}).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        _publish_news(db, nid, {'expectedVersion': 3}, withdraw=True)
        other = _save_news(db, staff, article, None)['newsId']
        _publish_news(db, other, {'expectedVersion': 1}, withdraw=False)
        assert db.execute("SELECT count(*) FROM notifications WHERE kind='news'").fetchone()[0] == 1
    assert article['title'] not in client.get(inbox).text
    single = dict(mode='follow', field='math.NT', slug=other, csrf='member')
    assert '已关注 数论' in client.post(url, data=single).text
    assert '＋ 关注 数论' in client.post(url, data={**single,'mode':'unfollow'}).text
