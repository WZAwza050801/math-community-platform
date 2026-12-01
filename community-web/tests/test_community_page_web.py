import html
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'community-page.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'community-page-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE communities SET pinned_topic_ids='[300,301]' WHERE id='nt'")
            for i in range(45):
                db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                  last_public_activity_at,views,views_known,reply_count,like_count,version,intent_id,topic_kind)
                  SELECT ?, 'nt', ?, author_id, 'published', 'public', '2026-11-28T00:00:00Z', ?,
                  0, 1, 0, 0, 1, NULL, ? FROM topics WHERE id=102""",
                  (300 + i, f'合成主题 {300 + i}', f'2026-11-{1+i%28:02}T00:00:00Z',
                   'proof_attempt' if i % 2 == 0 else 'discussion'))
        yield instance


def ids(text):
    return [int(value) for value in re.findall(r'data-topic-id="(\d+)"', text)]


def next_link(text):
    match = re.search(r'href="([^"]+)"[^>]*data-community-next', text)
    return html.unescape(match.group(1)) if match else None


def test_pinned_and_filtered_topics_do_not_repeat_across_pages(client):
    first = client.get('/communities/number-theory', params={'sort': 'new', 'kind': 'proof_attempt'})
    assert first.status_code == 200 and '置顶' in first.text
    first_ids = ids(first.text)
    assert first_ids[0] == 300 and first_ids.count(300) == 1 and 301 not in first_ids
    assert len(first_ids) == 21 and all(value % 2 == 0 for value in first_ids)
    link = next_link(first.text)
    assert link and 'sort=new' in link and 'kind=proof_attempt' in link
    second = client.get(link)
    assert second.status_code == 200 and 300 not in ids(second.text)
    assert set(first_ids).isdisjoint(ids(second.text)) and 342 in ids(second.text)
    assert 'kind=proof_attempt' in first.text and 'sort=activity' in first.text


def test_withdrawal_empty_filter_and_legacy_api(client):
    first = client.get('/communities/number-theory', params={'sort': 'new', 'kind': 'proof_attempt'})
    link = next_link(first.text)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id IN (300,342)")
    assert 342 not in ids(client.get(link).text)
    assert 300 not in ids(client.get('/communities/number-theory', params={'kind': 'proof_attempt'}).text)
    empty = client.get('/communities/number-theory', params={'kind': 'new_question'})
    assert '该类型暂无公开主题' in empty.text
    assert client.get('/communities/number-theory', params={'kind': 'bad'}).status_code == 422
    old_api = client.get('/api/v1/communities/number-theory').json()
    assert any(item['id'] == 301 for item in old_api['pinned'])


def test_expired_cursor_can_restart_the_same_filter(client):
    response = client.get('/communities/number-theory', params={'sort': 'new', 'kind': 'proof_attempt', 'cursor': 'invalid'})
    assert response.status_code == 409 and '刷新列表' in response.text and 'kind=proof_attempt' in response.text
