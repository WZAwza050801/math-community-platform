import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'p34-news-editor-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client, email):
    response = client.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False)
    assert response.status_code == 303, response.text


def staff_csrf(client):
    page = client.get('/staff/news')
    assert page.status_code == 200, page.text
    match = re.search(r'name="csrf" value="([^"]+)"', page.text)
    assert match
    return match.group(1)


def news_row(client, news_id):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute('SELECT * FROM news WHERE id = ?', (news_id,)).fetchone()
    assert row is not None
    return dict(row)


def draft_payload(client, **overrides):
    payload = {
        'csrf': staff_csrf(client), 'listState': 'draft', 'action': 'save',
        'title': 'P34 合成稿件', 'summary': 'P34 合成摘要', 'body': 'P34 合成正文',
        'sourceName': 'P34 合成来源', 'sourceUrl': '/sources/source-01',
        'sourcePublishedOn': '2026-12-18', 'editionOn': '2026-12-20',
        'problemUids': '', 'topicId': '', 'postNumber': '',
    }
    payload.update(overrides)
    return payload


def create_draft(client, **overrides):
    response = client.post('/staff/news', data=draft_payload(client, **overrides), follow_redirects=False)
    assert response.status_code == 303, response.text
    match = re.search(r'[?&]edit=(news-[0-9a-f]+)', response.headers['location'])
    assert match, response.headers['location']
    return match.group(1)


def test_editor_access_private_library_and_real_projection(client):
    anonymous = client.get('/staff/news', follow_redirects=False)
    assert anonymous.status_code == 303
    assert anonymous.headers['location'].startswith('/login?next=')
    assert '待编草稿不公开' not in anonymous.text

    login(client, 'lin.an@campus.example')
    member = client.get('/staff/news', follow_redirects=False)
    assert member.status_code == 303
    assert member.headers['location'].startswith('/login?next=')
    assert '待编草稿不公开' not in member.text
    client.post('/logout', follow_redirects=False)

    login(client, 'e@campus.example')
    news_id = create_draft(client, title='P34 权限与真实来源')
    page = client.get('/staff/news?state=draft')
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'private, no-store'
    assert '/static/staff-news.css?v=p34-r1' in page.text
    assert '/static/staff-news.js?v=p34-r1' in page.text
    assert '站务' in page.text and '上半是编辑器，下半是稿件库' in page.text
    assert f'data-news-id="{news_id}"' in page.text
    assert 'P34 合成来源' in page.text
    assert '版本' in page.text and '更新时间' in page.text
    assert 'data-news-action="publish"' in page.text
    assert 'data-news-title="P34 权限与真实来源"' in page.text
    assert re.search(r'<strong>2</strong> 篇草稿', page.text)


def test_preview_validation_and_csrf_do_not_write_and_preserve_input(client):
    login(client, 'e@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        before = conn.execute('SELECT COUNT(*) FROM news').fetchone()[0]

    preview = client.post('/staff/news', data=draft_payload(
        client, action='preview', title='P34 只预览不保存', body='正文 <预览标记>',
    ))
    assert preview.status_code == 200
    assert '稿件预览' in preview.text and '未保存' in preview.text
    assert '正文 &lt;预览标记&gt;' in preview.text
    assert 'P34 只预览不保存' not in client.get('/staff/news?state=draft').text

    invalid = client.post('/staff/news', data=draft_payload(
        client, title='P34 无效来源保留输入', summary='保留这段摘要',
        body='保留这段正文', sourceUrl='javascript:alert(1)',
    ))
    assert invalid.status_code == 422
    assert '请填写有效的原始来源链接。' in invalid.text
    assert 'value="P34 无效来源保留输入"' in invalid.text
    assert '保留这段摘要' in invalid.text and '保留这段正文' in invalid.text
    assert 'value="javascript:alert(1)"' in invalid.text

    missing_csrf = draft_payload(client, title='P34 无 CSRF 不写库')
    missing_csrf.pop('csrf')
    rejected = client.post('/staff/news', data=missing_csrf)
    assert rejected.status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM news').fetchone()[0] == before


def test_publish_update_withdraw_and_stale_operations_stay_consistent(client):
    login(client, 'e@campus.example')
    news_id = create_draft(client, title='P34 发布前标题')
    assert news_row(client, news_id)['version'] == 1
    # 创建另一份真正缺来源的稿件：拒绝发布且版本不变。
    incomplete_id = create_draft(client, title='P34 缺来源', sourceName='', sourceUrl='')
    blocked = client.post(f'/staff/news/{incomplete_id}/publish', data={
        'csrf': staff_csrf(client), 'listState': 'draft', 'expectedVersion': '1',
    })
    assert blocked.status_code == 422
    assert '发布前请补全来源名称和有效链接。' in blocked.text
    assert news_row(client, incomplete_id)['state'] == 'draft'
    assert news_row(client, incomplete_id)['version'] == 1

    published = client.post(f'/staff/news/{news_id}/publish', data={
        'csrf': staff_csrf(client), 'listState': 'draft', 'expectedVersion': '1',
    }, follow_redirects=False)
    assert published.status_code == 303
    assert 'state=published' in published.headers['location']
    assert news_row(client, news_id)['state'] == 'published'
    assert news_row(client, news_id)['version'] == 2
    assert client.get(f'/news/{news_id}').status_code == 200
    assert 'P34 发布前标题' in client.get('/news').text
    assert 'P34 发布前标题' in client.get('/staff/news?state=published').text

    saved = client.post('/staff/news', data=draft_payload(
        client, listState='published', newsId=news_id, expectedVersion='2',
        title='P34 发布后更新标题', summary='更新后的公开摘要', body='更新后的公开正文',
    ), follow_redirects=False)
    assert saved.status_code == 303
    current = news_row(client, news_id)
    assert current['state'] == 'published' and current['version'] == 3
    public = client.get(f'/news/{news_id}')
    assert public.status_code == 200
    assert 'P34 发布后更新标题' in public.text and '更新后的公开正文' in public.text
    assert 'P34 发布前标题' not in public.text

    stale = client.post(f'/staff/news/{news_id}/withdraw', data={
        'csrf': staff_csrf(client), 'listState': 'published', 'expectedVersion': '2',
    })
    assert stale.status_code == 409
    assert '稿件已有新版本' in stale.text
    assert news_row(client, news_id)['version'] == 3
    assert client.get(f'/news/{news_id}').status_code == 200

    withdrawn = client.post(f'/staff/news/{news_id}/withdraw', data={
        'csrf': staff_csrf(client), 'listState': 'published', 'expectedVersion': '3',
    }, follow_redirects=False)
    assert withdrawn.status_code == 303
    assert 'state=withdrawn' in withdrawn.headers['location']
    assert news_row(client, news_id)['state'] == 'withdrawn'
    assert news_row(client, news_id)['version'] == 4
    hidden = client.get(f'/news/{news_id}')
    assert hidden.status_code == 404 and 'P34 发布后更新标题' not in hidden.text
    assert 'P34 发布后更新标题' not in client.get('/news').text
    assert 'P34 发布后更新标题' not in client.get('/staff/news?state=published').text
    withdrawn_library = client.get('/staff/news?state=withdrawn')
    assert 'P34 发布后更新标题' in withdrawn_library.text
    assert 'data-news-action="publish"' in withdrawn_library.text
