"""Campus discussion pages on isolated trial data with real visibility checks."""
from contextlib import closing
from datetime import UTC, datetime, timedelta
from html import unescape
import re

import pytest

from site_app.db import connect
from test_trial_corrections import editions


def seed_threads(out):
    titles = ['紧性假设是否还能省去', '公开笔记：零点分布', '另一则零点笔记',
              '同调计算的公开笔记', '公开讨论 106', '计数缺失的主题']
    body = r"""把问题缩到永久编号 A：紧性假设在什么条件下可以省去。

先记下要用的记号：$X$ 紧致，$f$ 连续。

$$
\lim_{n \to \infty}\frac{1}{n}\sum_{k=1}^n f(k)=0
$$

```python
def check(x):
    return x > 0
```

参考讲义见 [合成讲义](https://example.invalid/notes)。"""
    now = datetime.now(UTC).replace(microsecond=0)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET nickname='林安' WHERE handle='member'")
        db.execute("UPDATE users SET nickname='乔北' WHERE handle='peer'")
        cid = db.execute("SELECT id FROM communities WHERE visibility='public' LIMIT 1").fetchone()[0]
        for i in range(24):
            title = titles[i] if i < len(titles) else f'讨论 {i}'
            stamp = (now - timedelta(hours=i+3)).isoformat()
            active = (now - timedelta(minutes=8 if i == 0 else 60*i)).isoformat()
            state = 'pending' if i == 23 else 'published'
            db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,
                       version,published_at,last_public_activity_at,topic_kind)
                       VALUES(?,?,?,'member',?,'public',0,1,?,?,'proof_attempt')""",
                       (601+i, cid, title, state, stamp, active))
            for n in range(1, 28 if not i else 2):
                text = {
                    1: body,
                    2: '第 2 楼先记下质疑的位置。\n\n如果去掉紧性，$f$ 的像集不一定闭。把 `compact` 换成 `sequentially compact` 试试。',
                    3: '这一楼公开讲解一个尚未核验的想法。\n\n$$\n' + ' + '.join([r'\frac{1}{n^2}'] * 12) + '\n$$',
                    4: '匿名回复',
                    5: '不应展示的楼层',
                }.get(n, '继续核对细节。')
                db.execute("""INSERT INTO posts(topic_id,post_number,author_id,source_markdown,state,created_at,
                              version,anonymous) VALUES(?,?,?,?,?,?,1,?)""",
                           (601+i, n, 'peer' if n%2 == 0 else 'member', text,
                            'withdrawn' if n == 5 else state, stamp, int(n == 4)))
        db.execute("""UPDATE posts SET quote_topic_id=601,quote_post_number=2,quote_source_version=1,
                      quote_excerpt='第 2 楼先记下质疑的位置。' WHERE topic_id=601 AND post_number=3""")
        db.execute("INSERT INTO topic_problems VALUES('a',601,1)")


@pytest.fixture
def board(editions):
    client, out = editions
    seed_threads(out)
    client.cookies.set('session', 'member')
    return client, out


def test_topic_list_uses_visible_counts_and_snapshot_pages(board):
    client, out = board
    listing = client.get('/discussions?sort=activity&size=10')
    assert listing.status_code == 200 and 'campus-discussions.css' in listing.text
    assert listing.text.count('class="ct-title"') == 10
    assert '26<span class="ct-unit">' in listing.text
    assert '/compose">发表主题' in listing.text and '讨论 23' not in listing.text
    path = unescape(re.search('href="([^"]+)" aria-label="下一页"', listing.text)[1])
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=611")
    second = client.get(path)
    assert 'sort=activity' in path and '讨论 10' not in second.text
    assert second.text.count('class="ct-title"') == 9
    back = unescape(re.search('href="([^"]+)" aria-label="上一页"', second.text)[1])
    assert '紧性假设' in client.get(back).text
    assert '讨论 23' not in client.get('/discussions?size=50').text
    assert client.get('/discussions?size=11').status_code == 422
    assert client.get('/discussions?cursor=invalid').status_code == 409
    assert '没有符合筛选条件' in client.get('/discussions?media=1').text


def test_floor_controls_respect_visibility_ownership_and_locking(board):
    client, out = board
    result = client.get('/discussions/601?window=1')
    assert result.status_code == 200 and 'ct-detail' in result.text
    assert '不应展示的楼层' not in result.text and '共 26 楼' in result.text
    assert 'href="/problems/a"' in result.text and 'href="/discussions/601/reply?postNumber=2"' in result.text
    assert '/posts/1/correct' in result.text and '/posts/2/correct' not in result.text
    assert 'data-discussion-guard=' in result.text and 'data-discussion-projection' in result.text
    fourth = result.text.split('id="post-4"', 1)[1].split('</section>', 1)[0]
    assert '匿名' in fourth and '乔北' not in fourth and '只看' not in fourth
    assert '第 5 楼已经撤下' in client.get('/discussions/601?postNumber=5').text
    footer = result.text.split('class="ct-bottom"', 1)[1]
    second = unescape(re.search(r'href="([^"]+)">2</a>', footer)[1])
    assert 'after=21' in second
    page = client.get(second).text
    assert 'id="post-22"' in page and 'id="post-27"' in page and 'id="post-21"' not in page
    reverse = client.get('/discussions/601?window=1&order=newest').text.split('class="ct-bottom"', 1)[1]
    assert 'after=8' in reverse
    assert 'class="discussion-pager"' not in client.get('/discussions/601?window=1&author=op').text.split('class="ct-bottom"', 1)[1]
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET reply_locked_at='2026-12-25' WHERE id=601")
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=601 AND post_number=2")
    locked = client.get('/discussions/601?window=1').text
    assert '主题已锁定' in locked and '/discussions/601/reply' not in locked
    assert '引用来源已撤下或不可用' in locked and '质疑的位置' not in locked
    client.cookies.clear()
    for url in ('/discussions', '/discussions/601?window=1'):
        assert client.get(url, follow_redirects=False).status_code == 303
