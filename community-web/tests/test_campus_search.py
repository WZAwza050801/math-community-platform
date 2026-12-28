"""P06 search, real index and synthetic campus editions."""
from contextlib import closing
from datetime import UTC, datetime, timedelta
from html import unescape
import re

import pytest

from site_app.db import connect, reindex
from site_app.trial_editions import content_digest
from test_campus_news import seed_news
from test_trial_corrections import editions


def seed_search(out):
    seed_news(out)
    now = datetime.now(UTC).replace(microsecond=0)
    title = '紧性假设在什么条件下可以省去'
    statement = '<!-- problem-markdown-v1 -->\n## ' + title + '\n### 陈述\n设 X 是局部紧的 Hausdorff 空间。若去掉紧性假设，某个收敛性结论是否仍然成立？'
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO trial_editions
                      SELECT uid,version+1,version,?,?,source_sha,?,NULL,? FROM trial_editions WHERE uid=?""",
                   (title, statement, content_digest(title, statement), (now - timedelta(days=2)).isoformat(), 'a'))
        db.execute("UPDATE trial_releases SET version=version+1 WHERE uid='a'")
        db.execute("UPDATE communities SET name='数论' WHERE visibility='public'")
        db.execute("UPDATE topics SET title='紧性假设的反例构造',published_at=? WHERE id=602",
                   ((now - timedelta(days=12)).isoformat(),))
        db.execute("UPDATE posts SET anonymous=1,source_markdown='给出一个不紧的反例，说明结论在一般情形下不成立。' WHERE topic_id=602")
        db.execute("UPDATE posts SET source_markdown='先讨论紧性假设的用法，再核对定理中的其他条件。[replyview]受限段落[/replyview]' WHERE topic_id=601 AND post_number=1")
        db.execute("UPDATE posts SET source_markdown='记录方法与参考文献。' WHERE topic_id>=603 AND post_number=1")
        db.execute("""UPDATE news SET title='紧性假设与收敛性研究的新进展',source_name='arXiv',
                      summary='论文比较了两类收敛性判据，逐一列出了证明用到的假设。',published_at=?
                      WHERE id='synthetic-news'""", ((now - timedelta(days=4)).isoformat(),))
        reindex(db)
        db.execute("UPDATE search_doc SET published_at='1990-01-01T00:00:00Z' WHERE kind='problem'")


@pytest.fixture
def member_search(editions):
    client, out = editions
    seed_search(out)
    client.cookies.set('session', 'member')
    return client, out


def kinds(page):
    return re.findall(r'data-search-kind="(\w+)"', page.text)


def test_p06_search_result_metadata_and_eligibility(member_search):
    client, out = member_search
    page = client.get('/search?q=紧性假设')
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'campus-search.css' in page.text and 'aria-label="提交全站搜索"' in page.text
    assert kinds(page) == ['discussion', 'problem', 'news', 'discussion']
    assert '版本入库' in page.text and '待核对' in page.text and '局部紧' in page.text
    assert '1990-01-01' not in page.text and 'problem-markdown' not in page.text
    assert all(client.get(href).status_code == 200
               for href in re.findall(r'href="(/[^"]+)" data-search-kind=', page.text))
    assert '匿名用户 · 数论' in page.text and 'arXiv' in page.text and '受限段落' not in page.text
    assert not kinds(client.get('/search?q=受限段落'))
    assert kinds(client.get('/search?q=紧性假设&period=week')) == ['discussion', 'problem', 'news']
    assert len(kinds(client.get('/search?q=紧性假设&period=month'))) == 4
    assert kinds(client.get('/search?q=数论&scope=community')) == ['community']
    assert kinds(client.get('/search?q=a&scope=problem')) == ['problem']
    assert kinds(client.get('/search?q=紧性假设&kind=proof_attempt')) == ['discussion', 'discussion']
    api = client.get('/api/v1/search?q=紧性假设').json()['items']
    assert api[0]['kind'] == 'problem' and all('caption' not in x for x in api)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET state='pending' WHERE id=601")
        db.execute("UPDATE communities SET visibility='private'")
        db.execute("UPDATE news SET state='withdrawn' WHERE id='synthetic-news'")
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert not kinds(client.get('/search?q=紧性假设'))
    client.cookies.clear()
    assert client.get('/search?q=紧性假设', follow_redirects=False).status_code == 303


def test_p06_scope_and_display_order(member_search):
    client, out = member_search
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET title='紧性假设' WHERE id=602")
        reindex(db)
    assert '/discussions/602' in client.get('/search?q=紧性假设').text.split('data-search-kind=', 1)[0]
    assert '/discussions/601' in client.get('/search?q=紧性假设&sort=new').text.split('data-search-kind=', 1)[0]
    assert '输入关键词' in client.get('/search?q=   ').text
    assert '请输入关键词' in client.get('/search?q=%22%22').text
    assert '200' in client.get('/search?q=' + '长' * 201).text
    for bad in ['scope=hidden', 'period=year', 'sort=views', 'size=0']:
        assert client.get('/search?q=x&' + bad).status_code == 422
    assert '没有找到' in client.get('/search?q=没有这个内容').text


def test_p06_snapshot_bound_to_filters_and_rechecked(member_search):
    client, out = member_search
    path = '/search?q=讨论&scope=discussion&sort=new&kind=proof_attempt&period=month'
    first = client.get(path)
    assert len(kinds(first)) == 10
    nxt = unescape(re.search('href="([^"]+)"[^>]*data-search-next', first.text)[1])
    assert all(s in nxt for s in ('period=month','scope=discussion','sort=new','kind=proof_attempt','size=10'))
    page = client.get(nxt)
    assert page.status_code == 200 and 'aria-label="上一页"' in page.text
    key = re.search('/discussions/([0-9]+)" data-search-kind', page.text)[1]
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (key,))
    assert '/discussions/' + key + '"' not in client.get(nxt).text
    for old, new in [('sort=new','sort=relevance'), ('size=10','size=20'), ('period=month','period=week')]:
        stale = client.get(nxt.replace(old, new))
        assert stale.status_code == 409 and '重新搜索' in stale.text
