import html
import base64
import io
import json
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from site_app.db import connect
from site_app.main import create_app
from site_app.read_api import discussion_list


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'list.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'list-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            for i in range(25):
                db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                  last_public_activity_at,views,views_known,reply_count,like_count,version,intent_id,topic_kind)
                  SELECT ?, 'nt', ?, author_id, 'published', 'public', '2026-11-28T00:00:00Z', ?,
                  0, 1, 0, 0, 1, NULL, NULL FROM topics WHERE id=102""",
                  (300 + i, f'合成讨论 {300 + i}', f'2026-11-{i+1:02}T00:00:00Z'))
            for topic_id, source, post_state, file_state in [
                (300, '公开图片', 'published', 'published'),
                (301, '[replyview]受限图片[/replyview]', 'published', 'published'),
                (302, '撤下的楼层图片', 'withdrawn', 'published'),
                (303, '撤下的图片', 'published', 'withdrawn'),
            ]:
                db.execute("INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                           "VALUES (?,1,'user-a',?,?, '2026-11-28T00:00:00Z',1)", (topic_id, source, post_state))
                db.execute("INSERT INTO attachments (id,topic_id,post_number,name,media_type,content,state) "
                           "SELECT ?,?,1,'image.png','image/png',content,? FROM attachments WHERE id='demo-image-1'",
                           (f'list-image-{topic_id}', topic_id, file_state))
        yield instance


def topic_ids(page):
    return [int(value) for value in re.findall(r'class="title-link" href="/discussions/(\d+)\?window=1"', page)]


def next_link(page):
    match = re.search(r'href="([^"]+)"[^>]*data-discussions-next', page)
    return html.unescape(match.group(1)) if match else None


def test_web_sort_community_and_cursor_keep_stable_public_results(client):
    newest = client.get('/discussions', params={'sort': 'new', 'community': 'number-theory'})
    assert newest.status_code == 200 and topic_ids(newest.text)[:3] == [300, 301, 302]
    assert '数论' in newest.text and 'name="community"' in newest.text and '发表：' in newest.text
    next_url = next_link(newest.text)
    assert next_url and 'sort=new' in next_url and 'community=number-theory' in next_url
    second = client.get(next_url)
    assert second.status_code == 200 and set(topic_ids(newest.text)).isdisjoint(topic_ids(second.text))
    assert 320 in topic_ids(second.text)
    active = client.get('/discussions', params={'sort': 'activity', 'community': 'number-theory'})
    assert '最近活动：' in active.text
    synthetic = [number for number in topic_ids(active.text) if number >= 300]
    assert synthetic[0] == 324 and synthetic != [number for number in topic_ids(newest.text) if number >= 300]


def test_snapshot_rechecks_withdrawn_topics_and_expired_cursor_can_refresh(client):
    first = client.get('/discussions', params={'sort': 'new', 'community': 'number-theory'})
    link = next_link(first.text)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=320")
    later = client.get(link)
    assert later.status_code == 200 and '合成讨论 320' not in later.text
    expired = client.get('/discussions', params={'sort': 'new', 'cursor': 'invalid'})
    assert expired.status_code == 409 and '刷新列表' in expired.text and 'href="/discussions?sort=new' in expired.text


def test_forged_cursor_cannot_reuse_snapshot_for_another_sort(client):
    first = client.get('/discussions', params={'sort': 'new', 'community': 'number-theory'})
    cursor = parse_qs(urlsplit(next_link(first.text)).query)['cursor'][0]
    payload = json.loads(base64.urlsafe_b64decode(cursor).decode())
    payload['signature'] = 'discussions:number-theory:activity'
    forged = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    response = client.get('/discussions', params={'sort': 'activity', 'community': 'number-theory', 'cursor': forged})
    assert response.status_code == 409 and '刷新列表' in response.text


def test_media_filter_and_card_view_show_only_unrestricted_public_images(client):
    params = {'sort': 'new', 'community': 'number-theory', 'media': 1}
    classic = client.get('/discussions', params={**params, 'view': 'list'})
    card = client.get('/discussions', params={**params, 'view': 'card'})
    assert classic.status_code == 200 and card.status_code == 200
    assert topic_ids(classic.text) == topic_ids(card.text)
    assert 300 in topic_ids(card.text) and not ({301, 302, 303} & set(topic_ids(card.text)))
    assert '/api/v1/attachments/list-image-300/thumbnail' in card.text and 'loading="lazy"' in card.text
    assert 'list-image-301' not in card.text and 'list-image-302' not in card.text and 'list-image-303' not in card.text
    assert 'view=card' in classic.text and 'view=list' in card.text
    old_api = client.get('/api/v1/discussions', params={'sort': 'new'}).json()
    assert all('thumbnail' not in item for item in old_api['items'])


def test_thumbnail_is_bounded_and_rechecks_visibility(client):
    path = '/api/v1/attachments/list-image-300/thumbnail'
    response = client.get(path)
    assert response.status_code == 200 and response.headers['content-type'] == 'image/png'
    assert response.headers['cache-control'] == 'no-store'
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.width <= 320 and image.height <= 180
    assert client.get('/api/v1/attachments/list-image-301/thumbnail').status_code == 404
    assert client.get('/api/v1/attachments/demo-pdf-1/thumbnail').status_code == 404
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachments SET state='withdrawn' WHERE id='list-image-300'")
    assert client.get(path).status_code == 404


def test_restricted_thumbnail_unlocks_only_for_current_public_replier(client):
    path = '/api/v1/attachments/list-image-301/thumbnail'
    token = client.post('/api/v1/auth/login', json={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}).json()['token']
    client.cookies.clear()
    headers = {'Authorization': 'Bearer ' + token}
    assert client.get(path, headers=headers).status_code == 404
    reply = client.post('/api/v1/discussions/301/replies', headers=headers, json={
        'sourceMarkdown': '公开回复', 'intentId': 'thumbnail-reply-unlock-01'})
    assert reply.status_code == 200 and reply.json()['state'] == 'published'
    assert client.get(path, headers=headers).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=301 AND post_number=?", (reply.json()['postNumber'],))
    assert client.get(path, headers=headers).status_code == 404


def test_invalid_media_or_view_is_rejected(client):
    assert client.get('/discussions', params={'media': 2}).status_code == 422
    assert client.get('/discussions', params={'view': 'unexpected'}).status_code == 422


def test_list_query_count_does_not_grow_per_topic(client):
    counts = []
    for limit in (1, 20):
        with connect(client.app.state.settings.db_path) as db:
            queries = []
            db.set_trace_callback(queries.append)
            listing = discussion_list(db, 'http://127.0.0.1:8000', sort='new', community=None,
                                      cursor=None, limit=limit, forum_ok=True, include_thumbnails=True)
            assert len(listing['items']) == limit
            counts.append(sum(query.lstrip().upper().startswith('SELECT') for query in queries))
    assert counts[1] <= counts[0] + 1
