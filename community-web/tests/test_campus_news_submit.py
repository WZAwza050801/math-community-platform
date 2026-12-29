"""Member news submissions, isolated trial fixtures and real editor actions."""
from contextlib import closing
from html import unescape
import re

from site_app.db import connect
from test_trial_corrections import editions


PATH = '/account/news'


def hidden(page, name):
    return unescape(re.search(f'name="{name}" value="([^"]+)"', page)[1])


def article(client):
    page = client.get(PATH)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'campus-news-submit.css' in page.text and 'channel-news' in page.text
    assert 'href="/news" title="数学新闻" aria-label="数学新闻" aria-current="page"' in page.text
    assert '去验证邮箱' not in page.text
    return dict(title='研究简报', sourceName='合成研究所', sourceUrl='https://example.invalid/brief',
                summary='只给编辑的摘要', body='核对 $x^2$ 和图片。', csrf=hidden(page.text, 'csrf'),
                intentId=hidden(page.text, 'intentId'))


def test_submit_and_track_only_own_original_receipt(editions):
    client, out = editions
    client.cookies.set('session', 'member')
    data = article(client)
    for _ in range(2):
        saved = client.post(PATH, data=data)
        assert saved.status_code == 200 and '已进入编辑草稿' in saved.text
        assert 'href="/account/posts#my-news"' in saved.text and 'no-store' in saved.headers['cache-control']
    with closing(connect(out / 'index.sqlite')) as db, db:
        records = db.execute('SELECT id,state FROM news').fetchall()
        assert len(records) == 1 and records[0]['state'] == 'draft'
        nid = records[0]['id']
        db.execute("UPDATE users SET roles=? WHERE handle='staff'", ('["news_editor"]',))
    assert nid in saved.text and nid not in client.get('/news').text
    assert nid + ' · 待审' in client.get('/account/posts?state=pending').text
    assert nid not in client.get('/account/posts?state=published').text
    conflict = client.post(PATH, data={**data, 'title': '修改后重发'})
    assert conflict.status_code == 409 and '修改后重发' in conflict.text
    assert hidden(conflict.text, 'intentId') != data['intentId']

    client.cookies.set('session', 'peer')
    duplicate = client.post(PATH, data={**article(client), 'title': '另一份投稿', 'body': '保留正文 <草稿>'})
    assert '未作为新稿送出' in duplicate.text and '保留正文 &lt;草稿&gt;' in duplicate.text
    assert nid not in duplicate.text and nid not in client.get('/account/posts').text
    client.cookies.set('session', 'staff')
    queue = client.get('/staff/news')
    assert '研究简报' in queue.text
    csrf = hidden(queue.text, 'csrf')
    url = '/staff/news/' + nid
    assert client.post(url + '/publish', data=dict(csrf=csrf, listState='draft', expectedVersion='1'),
                       follow_redirects=False).status_code == 303
    client.cookies.set('session', 'member')
    published = client.get('/account/posts?state=published').text
    assert nid + ' · 已公开' in published and f'href="/news/{nid}"' in published
    assert 'formula-inline' in client.get('/news/' + nid).text
    assert '取消关注评论' in client.get('/news/' + nid).text
    with closing(connect(out / 'index.sqlite')) as db:
        assert [r[0] for r in db.execute('SELECT user_id FROM news_watches WHERE news_id=?', (nid,))] == ['member']
    client.cookies.set('session', 'staff')
    assert client.post(url + '/withdraw', data=dict(csrf=csrf, listState='published', expectedVersion='2'),
                       follow_redirects=False).status_code == 303
    client.cookies.set('session', 'member')
    withdrawn = client.get('/account/posts').text
    assert nid + ' · 已撤下' in withdrawn and f'href="/news/{nid}"' not in withdrawn
    assert '研究简报' not in withdrawn


def test_validation_preserves_draft_without_writing(editions):
    client, out = editions
    client.cookies.set('session', 'member')
    data = article(client)
    for change, status in [({'csrf': 'invalid'}, 403), ({'sourceName': ' '}, 422),
                           ({'sourceUrl': 'javascript:alert(1)'}, 422), ({'sourceUrl': ''}, 422),
                           ({'title': ' '}, 422), ({'summary': ' '}, 422)]:
        failed = client.post(PATH, data={**data, **change})
        assert failed.status_code == status and 'role="alert"' in failed.text
        assert data['body'] in failed.text and data['intentId'] in failed.text
    with closing(connect(out / 'index.sqlite')) as db:
        assert not db.execute("SELECT 1 FROM news").fetchone()
    assert '已进入编辑草稿' in client.post(PATH, data=data).text


def test_news_submission_email_gate(editions):
    client, out = editions
    client.cookies.clear()
    guest = client.get(PATH, follow_redirects=False)
    assert guest.status_code == 303 and guest.headers['location'] == '/login?next=%2Faccount%2Fnews'
    client.cookies.set('session', 'member')
    data = article(client)
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET email_verified=0 WHERE handle='member'")
    blocked = client.get(PATH)
    assert blocked.status_code == 403 and 'no-store' in blocked.headers['cache-control']
    assert 'href="/verify"' in blocked.text and 'fieldset disabled' in blocked.text
    assert all(marker not in blocked.text for marker in ('name="csrf"', 'name="intentId"', 'data-research-owner'))
    assert client.post(PATH, data=data).status_code == 403
    assert client.get('/news').status_code == 403
    with closing(connect(out / 'index.sqlite')) as db:
        assert not db.execute("SELECT 1 FROM news").fetchone()
