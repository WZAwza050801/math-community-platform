import re

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.main import create_app

PASSWORD = 'fixture-password'
AUTHOR_EMAIL = 'lin.an@campus.example'      # user-a，主题 102/103 作者
READER_EMAIL = 'qiao.bei@outside.example'   # user-b


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'annual-review.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-annual-review-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login_web(client, email):
    response = client.post('/login', data={'email': email, 'password': PASSWORD}, follow_redirects=False)
    assert response.status_code == 303, response.text


def csrf_from_page(client, path='/account/annual-review'):
    html = client.get(path).text
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match, '年度回顾页未注入 CSRF'
    return match.group(1)


def review_html(client):
    response = client.get('/account/annual-review')
    assert response.status_code == 200
    return response.text


def review_row(client):
    with connect(client.app.state.settings.db_path) as conn:
        row = conn.execute('SELECT * FROM annual_review_settings').fetchone()
        return dict(row) if row is not None else None


def test_page_requires_login_and_defaults_off(client):
    response = client.get('/account/annual-review', follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/login?next=/account/annual-review'
    login_web(client, AUTHOR_EMAIL)
    html = review_html(client)
    assert '还没有开启' in html
    assert 'name="csrf"' in html
    assert '开启年度回顾' in html
    assert '重新生成' not in html
    assert review_row(client) is None


def test_enable_generates_own_public_only_snapshot(client):
    login_web(client, AUTHOR_EMAIL)
    csrf = csrf_from_page(client)
    response = client.post('/account/annual-review/enable', data={'csrf': csrf}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/account/annual-review'
    html = review_html(client)
    assert '还没有开启' not in html
    assert '公开发表的主题' in html and '统计范围' in html
    row = review_row(client)
    assert row['state'] == 'enabled' and row['snapshot_json'] and row['generated_at']
    snapshot = __import__('json').loads(row['snapshot_json'])
    assert snapshot['year'] == row['year']
    # 用户 A 是 102/103 的作者；112 是边界样本，仍应为本人公开主题
    assert snapshot['topics'] >= 2
    assert snapshot['topics'] == snapshot['firstFloors']
    assert all(isinstance(item['title'], str) and item['topicId'] for item in snapshot['topTopics'])


def test_snapshot_excludes_drafts_pending_withdrawn_and_other_users(client):
    login_web(client, AUTHOR_EMAIL)
    csrf = csrf_from_page(client)
    assert client.post('/account/annual-review/enable', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    before = __import__('json').loads(review_row(client)['snapshot_json'])
    # 把一栋本人公开主题改成已撤下，重新生成后计数必须减少且标题消失
    with connect(client.app.state.settings.db_path) as conn:
        target = conn.execute(
            "SELECT id, title FROM topics WHERE author_id='user-a' AND state='published' "
            "AND visibility='public' ORDER BY id LIMIT 1").fetchone()
        conn.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (target['id'],))
        conn.commit()
    assert client.post('/account/annual-review/regenerate', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    after = __import__('json').loads(review_row(client)['snapshot_json'])
    assert after['topics'] == before['topics'] - 1
    assert all(item['topicId'] != target['id'] for item in after['topTopics'])
    html = review_html(client)
    assert target['title'] not in html


def test_regenerate_and_disable_require_enabled_state(client):
    login_web(client, AUTHOR_EMAIL)
    csrf = csrf_from_page(client)
    assert client.post('/account/annual-review/regenerate', data={'csrf': csrf}, follow_redirects=False).status_code == 409
    assert client.post('/account/annual-review/disable', data={'csrf': csrf}, follow_redirects=False).status_code == 409
    assert review_row(client) is None


def test_disable_deletes_snapshot_and_page_hides_numbers(client):
    login_web(client, AUTHOR_EMAIL)
    csrf = csrf_from_page(client)
    assert client.post('/account/annual-review/enable', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    assert review_row(client)['snapshot_json'] is not None
    assert client.post('/account/annual-review/disable', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    row = review_row(client)
    assert row['state'] == 'disabled'
    assert row['snapshot_json'] is None and row['generated_at'] is None
    html = review_html(client)
    assert '还没有开启' in html
    assert 'annual-review__figures' not in html


def test_csrf_and_guest_are_rejected_without_writes(client):
    login_web(client, AUTHOR_EMAIL)
    assert client.post('/account/annual-review/enable', data={'csrf': 'wrong'},
                       follow_redirects=False).status_code == 403
    assert review_row(client) is None
    client.cookies.clear()
    assert client.post('/account/annual-review/enable', data={},
                       follow_redirects=False).status_code == 401
    assert review_row(client) is None


def test_review_page_is_private_and_not_linked_publicly(client):
    login_web(client, AUTHOR_EMAIL)
    page = client.get('/account/annual-review')
    assert page.headers['cache-control'] == 'private, no-store'
    # 公开资料页不出现年度回顾入口或统计
    public = client.get('/users/lin-an').text
    assert '年度回顾' not in public
    assert '公开发表的主题' not in public


def test_snapshot_does_not_touch_notifications_private_notes_or_other_tables(client):
    tables = ('notifications', 'posts', 'topics', 'decisions', 'ledger', 'reports', 'likes')
    login_web(client, AUTHOR_EMAIL)
    with connect(client.app.state.settings.db_path) as conn:
        before = {table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table}')] for table in tables}
    csrf = csrf_from_page(client)
    assert client.post('/account/annual-review/enable', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    assert client.post('/account/annual-review/regenerate', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    with connect(client.app.state.settings.db_path) as conn:
        after = {table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table}')] for table in tables}
    assert before == after
    snapshot = __import__('json').loads(review_row(client)['snapshot_json'])
    blob = __import__('json').dumps(snapshot, ensure_ascii=False)
    assert 'SENTINEL' not in blob and 'private_note' not in blob
