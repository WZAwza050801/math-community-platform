import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'error-states.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'error-states-test-secret')
    with TestClient(create_app()) as test_client:
        yield test_client


def test_missing_content_and_service_failure_have_distinct_safe_exits(client):
    missing = client.get('/discussions/99999?window=1')
    assert missing.status_code == 404
    assert '<article class="wrap reading">' in missing.text
    assert '<h1>这项内容现在不可用</h1>' in missing.text
    assert 'href="/"' in missing.text and '>重试</a>' not in missing.text
    assert 'name="q" value="" autofocus' not in missing.text

    unavailable = client.get('/discussions/102?postNumber=70', headers={'x-demo-forum': 'down'})
    assert unavailable.status_code == 503
    assert '<h1>服务暂时不可用</h1>' in unavailable.text
    assert '<a href="">重试</a>' in unavailable.text
    assert 'name="q" value="" autofocus' not in unavailable.text

    api = client.get('/api/v1/discussions/102/post-window', headers={'x-demo-forum': 'down'})
    assert api.status_code == 503 and api.json()['error']['code'] == 'forum_unavailable'


def test_invalid_web_address_gets_readable_error_without_changing_api_validation(client):
    page = client.get('/discussions/not-a-number')
    assert page.status_code == 422
    assert '<h1>操作未完成</h1>' in page.text and '链接参数无效' in page.text
    assert 'href="/"' in page.text
    api = client.get('/api/v1/discussions/not-a-number')
    assert api.status_code == 422 and api.json()['detail'][0]['loc'] == ['path', 'topic_id']


def test_post_error_does_not_offer_resubmission_or_cache_private_state(client):
    response = client.post('/discussions/102/posts/1/like', data={'desired': '1'})
    assert response.status_code == 401
    assert '<h1>需要登录</h1>' in response.text
    assert '<a href="/login">前往登录</a>' in response.text
    assert '>重试</a>' not in response.text
    assert 'private' in response.headers['cache-control'] and 'no-store' in response.headers['cache-control']

    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    forbidden = client.post('/discussions/102/posts/1/like', data={'desired': '1', 'likeCsrf': 'invalid'})
    assert forbidden.status_code == 403
    assert '<h1>无法完成这项操作</h1>' in forbidden.text
    assert '页面已失效' in forbidden.text
    assert '>重试</a>' not in forbidden.text


@pytest.mark.parametrize('path', ['/discussions?sort=new', '/communities/number-theory'])
def test_unavailable_lists_offer_retry_without_faking_an_empty_list(client, path):
    response = client.get(path, headers={'x-demo-forum': 'down'})
    assert response.status_code == 200
    assert '讨论暂时不能核对' in response.text
    assert '<a href="">重试</a>' in response.text
