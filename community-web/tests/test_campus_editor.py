"""Campus compose, reply and current-visibility quote forms."""
from contextlib import closing
from html import unescape
import re

from site_app.db import connect
from test_campus_discussions import board
from test_trial_corrections import editions


def fields(page):
    return {name: unescape(re.search(f'name="{name}" value="([^"]+)"', page)[1])
            for name in ('writeCsrf', 'intentId')}


def test_compose_from_board_and_problem(board):
    client, out = board
    path = re.search(r'href="(/communities/[^"]+/compose)">发表主题', client.get('/discussions').text)[1]
    page = client.get(path)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'campus-editor.css' in page.text and 'data-editor-draft' in page.text
    assert page.text.count('type="radio" name="topicKind"') == 4
    linked = client.get('/internal/problems/a/discuss')
    assert 'campus-editor.css' in linked.text and 'name="problemUid" value="a"' in linked.text
    assert 'value="discussion" checked' in linked.text
    failed = client.post(path, data=dict(fields(page.text), writeCsrf='wrong', title='保留标题',
                                         sourceMarkdown='保留正文', topicKind='new_question', anonymous='1'))
    assert failed.status_code == 403 and 'campus-editor.css' in failed.text
    assert '保留标题' in failed.text and '保留正文' in failed.text and 'value="new_question" checked' in failed.text
    assert 'name="anonymous" value="1" checked' in failed.text
    data = dict(fields(page.text), title='紧性讨论的后续', sourceMarkdown='先考虑 $f(x)$ 的像集。',
                topicKind='proof_attempt', researchContributionKind='', anonymous='1')
    for _ in range(2):
        result = client.post(path, data=data, follow_redirects=False)
        assert result.status_code == 303 and '/account/posts' in result.headers['location']
    with closing(connect(out / 'index.sqlite')) as db:
        rows = db.execute("""SELECT topic_kind, anonymous, source_markdown FROM topics t
                             JOIN posts p ON p.topic_id=t.id WHERE title=?""", (data['title'],)).fetchall()
        assert [tuple(row) for row in rows] == [('proof_attempt', 1, data['sourceMarkdown'])]


def test_reply_with_and_without_quote(board):
    client, out = board
    path = '/discussions/601/reply'
    page = client.get(path)
    assert '回复讨论' in page.text and 'name="excerpt"' not in page.text
    result = client.post(path, data=dict(fields(page.text), sourceMarkdown='先检查定义。'), follow_redirects=False)
    assert result.status_code == 303 and '#post-' in result.headers['location']
    quote = client.get(path + '?postNumber=2')
    assert 'data-fresh-quote' in quote.text and '乔北' in quote.text and '第 2 楼先记下质疑的位置。' in quote.text
    assert 'no-store' in quote.headers['cache-control'] and 'data-vote=' in quote.text
    data = dict(fields(quote.text), sourceMarkdown='再检查一下 $x$。', postNumber='2', excerpt='质疑的位置', anonymous='1')
    result = client.post(path, data=data, follow_redirects=False)
    assert result.status_code == 303 and '#post-' in result.headers['location']
    with closing(connect(out / 'index.sqlite')) as db:
        row = db.execute("""SELECT quote_post_number, quote_excerpt, anonymous FROM posts
                            WHERE topic_id=601 AND source_markdown=?""", (data['sourceMarkdown'],)).fetchone()
        assert tuple(row) == (2, '质疑的位置', 1)
    masked = client.get(path + '?postNumber=4')
    assert '匿名用户' in masked.text and '乔北' not in masked.text
    assert client.get(path + '?postNumber=5').status_code == 404


def test_quote_failure_retains_own_work_only(board):
    client, out = board
    path = '/discussions/601/reply'
    page = client.get(path + '?postNumber=2')
    data = dict(fields(page.text), postNumber='2', excerpt='质疑的位置', anonymous='1', sourceMarkdown='保留我的分析')
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE posts SET source_markdown='已更正',version=2 WHERE topic_id=601 AND post_number=2")
    stale = client.post(path, data=data)
    assert stale.status_code == 422 and '原摘录已失效' in stale.text and '质疑的位置' not in stale.text
    assert '保留我的分析' in stale.text and 'name="anonymous" value="1" checked' in stale.text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=601 AND post_number=2")
        db.execute("UPDATE topics SET reply_locked_at=CURRENT_TIMESTAMP WHERE id=602")
    gone = client.post(path, data=data)
    assert gone.status_code == 404 and '保留我的分析' in gone.text and '质疑的位置' not in gone.text
    assert 'data-vote=' not in gone.text and 'type="submit" disabled' in gone.text
    locked = client.get('/discussions/602/reply')
    assert 'type="submit" disabled' in locked.text
    client.cookies.clear()
    for url in (path, path + '?postNumber=1', '/communities/research-problems/compose', '/internal/problems/a/discuss'):
        guest = client.get(url, follow_redirects=False)
        assert guest.status_code == 303 and guest.headers['location'].startswith('/login?next=')
