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
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as test_client:
        yield test_client


def _login(client):
    response = client.post('/login', data={
        'email': 'qiao.bei@outside.example', 'password': 'fixture-password'
    }, follow_redirects=False)
    assert response.status_code == 303


def test_plain_reply_uses_shared_editor_without_quote(client):
    _login(client)
    discussion = client.get('/discussions/102')
    assert 'href="/discussions/102/reply"' in discussion.text
    assert '<div class="thread" role="region" aria-label="讨论楼层">' in discussion.text
    page = client.get('/discussions/102/reply')
    assert page.status_code == 200
    assert 'name="excerpt"' not in page.text
    assert 'data-editor-math' in page.text and 'data-content-preview' in page.text
    assert 'data-editor-workspace' in page.text
    assert '正文以源码保存' in page.text
    assert len(re.findall(r'<textarea\b[^>]*name="sourceMarkdown"', page.text)) == 1
    assert re.search(r'<textarea\b[^>]*name="sourceMarkdown"[^>]*\brequired', page.text)
    visual = re.search(r'<div\b[^>]*data-editor-visual\b[^>]*>', page.text).group()
    assert 'role="textbox"' in visual and 'aria-multiline="true"' in visual
    assert 'contenteditable="false"' in visual and 'hidden' in visual and 'name=' not in visual
    assert '有限可视编辑支持标题和单层文字格式中的单个文字片段' in page.text
    assert '公式源码、换行和复杂结构只读' in page.text
    assert 'data-editor-codemirror hidden' in page.text
    scripts = ['/static/vendor/codemirror/codemirror.js', '/static/editor-codemirror.js',
               '/static/editor-source-model.js', '/static/editor-visual.js', '/static/editor-math.js']
    positions = [page.text.index(script) for script in scripts]
    assert positions == sorted(positions)
    assert client.get(scripts[0]).status_code == 200
    assert 'data-editor-surface="source"' in page.text and 'data-editor-surface="visual"' in page.text
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    source = '普通回复与公式 \\(x+1\\)\n\n# 标题\n\n$y^2$ 与 `代码 $z$`\n\n[u]保留源文[/u]'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source})
    assert preview.status_code == 200 and '普通回复与公式' in preview.json()['html']
    response = client.post('/discussions/102/reply', data={
        'sourceMarkdown': source, 'intentId': 'plain-reply-l178',
        'writeCsrf': csrf,
    }, follow_redirects=False)
    assert response.status_code == 303
    page = client.get(response.headers['location'])
    assert '普通回复与公式' in page.text
    payload = client.get('/api/v1/discussions/102').json()
    post = next(item for item in payload['posts'] if '普通回复与公式' in item['sourceMarkdown'])
    assert post['quoteRef'] is None
    assert post['sourceMarkdown'] == source


def test_plain_reply_failed_submit_keeps_body_without_adding_quote(client):
    _login(client)
    response = client.post('/discussions/102/reply', data={
        'sourceMarkdown': '\n需要保留的中文草稿', 'intentId': 'plain-error-l178', 'writeCsrf': 'invalid'
    })
    assert response.status_code == 403
    assert re.search(r'<textarea\b[^>]*name="sourceMarkdown"[^>]*>\n\n需要保留的中文草稿</textarea>', response.text)
    assert 'name="excerpt"' not in response.text
    assert 'data-editor-workspace' in response.text
    assert 'data-preview-toggle' in response.text


def test_plain_reply_respects_premoderation(client):
    _login(client)
    page = client.get('/discussions/105/reply')
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/discussions/105/reply', data={
        'sourceMarkdown': '等待审核的普通回复', 'intentId': 'plain-pending-l178', 'writeCsrf': csrf
    }, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'].startswith('/account/posts')
    assert '等待审核的普通回复' not in client.get('/discussions/105').text
    own = client.get(response.headers['location'])
    assert '等待审核的普通回复' in own.text and '待审' in own.text


def test_quoted_reply_shows_origin_and_returns_to_new_floor(client):
    _login(client)
    page = client.get('/discussions/102/reply?postNumber=3')
    assert page.status_code == 200
    assert 'no-store' in page.headers['cache-control']
    assert 'href="/discussions/102?postNumber=3#post-3"' in page.text
    assert '林安' in page.text
    assert '<time datetime=' in page.text
    assert 'data-editor-workspace' in page.text
    assert 'data-preview-output' in page.text
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    data = {'postNumber': '3', 'excerpt': '', 'sourceMarkdown': '引用后新增的楼层',
            'intentId': 'quote-navigation-l184', 'writeCsrf': csrf}
    response = client.post('/discussions/102/reply', data=data, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers['location']
    assert re.fullmatch(r'/discussions/102\?postNumber=(\d+)#post-\1', location)
    assert location != '/discussions/102?postNumber=3#post-3'
    assert '引用后新增的楼层' in client.get(location).text
    replay = client.post('/discussions/102/reply', data=data, follow_redirects=False)
    assert replay.headers['location'] == location


def test_quoted_reply_report_uses_session_csrf_and_returns_receipt(client):
    _login(client)
    page = client.get('/discussions/102/reply?postNumber=3')
    write_csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    report_csrf = re.search(r'name="reportCsrf" value="([^"]+)"', page.text).group(1)
    assert report_csrf == write_csrf
    response = client.post('/discussions/102/report', data={
        'reportCsrf': report_csrf,
        'intentId': 'quote-report-l184',
        'postNumber': '3',
        'ruleCode': 'spam',
        'note': '引用回复页举报链路回归测试',
    }, follow_redirects=False)
    assert response.status_code == 303
    assert re.fullmatch(r'/account/reports/rep-[a-f0-9]+', response.headers['location'])
    receipt = client.get(response.headers['location'])
    assert receipt.status_code == 200 and '举报已受理' in receipt.text


def test_quoted_pending_reply_returns_to_private_submissions(client):
    _login(client)
    page = client.get('/discussions/105/reply?postNumber=1')
    assert page.status_code == 200
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/discussions/105/reply', data={
        'postNumber': '1', 'excerpt': '', 'sourceMarkdown': '等待审核的引用回复',
        'intentId': 'quote-pending-l184', 'writeCsrf': csrf,
    }, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'].startswith('/account/posts')
    assert '等待审核的引用回复' not in client.get('/discussions/105').text
    own = client.get(response.headers['location'])
    assert '等待审核的引用回复' in own.text and '待审' in own.text


def test_invalid_quote_number_keeps_draft(client):
    _login(client)
    page = client.get('/discussions/102/reply')
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/discussions/102/reply', data={
        'postNumber': 'not-a-number', 'sourceMarkdown': '无效楼号时保留草稿',
        'intentId': 'quote-invalid-l184', 'writeCsrf': csrf,
    })
    assert response.status_code == 422
    assert '无效楼号时保留草稿' in response.text


@pytest.mark.parametrize('change,expected', [('withdrawn', 404), ('corrected', 422)])
def test_quote_changed_after_open_keeps_reply_and_rechecks_origin(client, change, expected):
    _login(client)
    page = client.get('/discussions/102/reply?postNumber=3')
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        if change == 'withdrawn':
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3")
        else:
            db.execute("UPDATE posts SET source_markdown='updated original', version=version+1 WHERE topic_id=102 AND post_number=3")
    response = client.post('/discussions/102/reply', data={
        'postNumber': '3', 'excerpt': '这一楼公开讲解', 'sourceMarkdown': '原楼变更后保留的草稿',
        'intentId': 'quote-changed-' + change, 'writeCsrf': csrf,
    })
    assert response.status_code == expected
    assert '原楼变更后保留的草稿' in response.text
    assert ('href="/discussions/102?postNumber=3#post-3"' in response.text) == (change == 'corrected')


def test_my_reply_page_hides_parent_title_when_topic_becomes_private(client):
    _login(client)
    page = client.get('/discussions/102/reply')
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    posted = client.post('/discussions/102/reply', data={
        'sourceMarkdown': '<script>自有回复</script>', 'intentId': 'own-reply-private-l184', 'writeCsrf': csrf,
    }, follow_redirects=False)
    assert posted.status_code == 303
    assert posted.headers['location'] in client.get('/account/posts').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET visibility='private' WHERE id=102")
    own = client.get('/account/posts')
    assert '原讨论不可见' in own.text
    assert '紧性假设是否还能省去' not in own.text
    assert posted.headers['location'] not in own.text
    assert '&lt;script&gt;自有回复&lt;/script&gt;' in own.text
