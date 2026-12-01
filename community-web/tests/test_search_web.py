import html
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect, reindex
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'search.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-search-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        with connect(instance.app.state.settings.db_path) as db:
            for i in range(25):
                db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                    last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind)
                    SELECT ?,community_id,?,author_id,'published','public','2026-11-28T00:00:00Z',
                    '2026-11-28T00:00:00Z',0,1,0,0,1,? FROM topics WHERE id=102""",
                    (300+i, f'合成搜索 {300+i}', 'proof_attempt' if i % 2 == 0 else 'discussion'))
            reindex(db)
        yield instance


def test_community_search_and_existing_scopes(client):
    old = client.get('/api/v1/search', params={'q': 'Q-A'}).json()
    assert old['items'][0]['id'] == 'Q-A' and old['items'][0]['kind'] == 'problem'
    communities = client.get('/api/v1/search', params={'q': '数论', 'scope': 'community'}).json()
    assert any(item['id'] == 'number-theory' for item in communities['items'])
    assert not any(item['kind'] == 'community' for item in client.get('/api/v1/search', params={'q': '数论'}).json()['items'])
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET visibility='private' WHERE slug='number-theory'")
    assert client.get('/api/v1/search', params={'q': '数论', 'scope': 'community'}).json()['items'] == []
    assert client.get('/api/v1/search', params={'q': '合成', 'community': 'number-theory'}).status_code == 404


def test_search_rechecks_old_index_against_restricted_attachment_links(client):
    with connect(client.app.state.settings.db_path) as db:
        attachment = db.execute('SELECT id FROM attachments WHERE topic_id=102 AND post_number=3 LIMIT 1').fetchone()['id']
        db.execute('UPDATE attachments SET post_number=1 WHERE id=?', (attachment,))
        path = f'/api/v1/attachments/{attachment}/content'
        db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=1',
                   (f'公开 [PRIVATE-SEARCH-LABEL]({path}) [replyview]SECRET[/replyview]',))
        reindex(db)
        index = db.execute("SELECT body FROM search_doc WHERE doc_key='discussion:102'").fetchone()['body']
        assert 'private-search-label' not in index and attachment not in index
        # Simulate an index generated before the restriction or upgrade.
        db.execute("UPDATE search_doc SET body='private-search-label', normalized_title='其他' WHERE doc_key='discussion:102'")
        db.execute("UPDATE search_fts SET body='private-search-label' WHERE doc_key='discussion:102'")
    result = client.get('/api/v1/search', params={'q': 'PRIVATE-SEARCH-LABEL', 'scope': 'discussion'}).json()
    assert not any(item['id'] == '102' for item in result['items'])


def test_filtered_cursor_and_permission_changes(client):
    params = {'q': '合成', 'scope': 'discussion', 'community': 'number-theory', 'kind': 'proof_attempt', 'limit': 1}
    first = client.get('/api/v1/search', params=params).json()
    assert first['items'] and first['nextCursor']
    cursor = first['nextCursor']
    assert client.get('/api/v1/search', params={**params, 'cursor': cursor, 'kind': 'discussion'}).status_code == 409
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=302")
    second = client.get('/api/v1/search', params={**params, 'cursor': cursor}).json()
    assert not any(item['id'] == '302' for item in second['items'])
    assert client.get('/api/v1/search', params={'q': '合成', 'kind': 'bad'}).status_code == 422
    assert client.get('/api/v1/search', params={'q': 'Q-A', 'scope': 'problem', 'kind': 'discussion'}).status_code == 422


def test_search_page_next_and_recovery(client):
    page = client.get('/search', params={'q': '合成', 'scope': 'discussion', 'community': 'number-theory'})
    assert page.status_code == 200
    href = html.unescape(re.search(r'href="([^"]+)"[^>]*data-search-next', page.text).group(1))
    assert 'community=number-theory' in href
    assert client.get(href).status_code == 200
    expired = client.get('/search', params={'q': '合成', 'scope': 'discussion', 'cursor': 'invalid'})
    assert expired.status_code == 409 and '重新搜索' in expired.text
    assert '请输入关键词' in client.get('/search', params={'q': ''}).text


def test_zero_twenty_and_twenty_one_results(client):
    assert '没有找到' in client.get('/search', params={'q': '找不到这个合成词'}).text
    with connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET title='边界数量 ' || id WHERE id BETWEEN 300 AND 319")
        reindex(db)
    twenty = client.get('/search', params={'q': '边界数量', 'scope': 'discussion'})
    assert twenty.text.count('class="search-results"') == 1
    assert 'data-search-next' not in twenty.text and '没有更多了' in twenty.text
    with connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET title='边界数量 ' || id WHERE id=320")
        reindex(db)
    twenty_one = client.get('/search', params={'q': '边界数量', 'scope': 'discussion'})
    href = html.unescape(re.search(r'href="([^"]+)"[^>]*data-search-next', twenty_one.text).group(1))
    assert '边界数量 320' in client.get(href).text


def test_stale_index_private_topics_do_not_create_result_cursor(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='private' WHERE id BETWEEN 301 AND 324")
    result = client.get('/api/v1/search', params={'q': '合成', 'scope': 'discussion', 'limit': 1}).json()
    assert [item['id'] for item in result['items']] == ['300']
    assert result['nextCursor'] is None
