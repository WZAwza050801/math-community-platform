import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'preview-position.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'preview-position-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


@pytest.mark.parametrize('url', [
    '/discussions/102/reply', '/discussions/102/reply?postNumber=3', '/communities/number-theory/compose',
])
def test_preview_appears_in_editor_before_attachment_list(client, url):
    response = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    client.cookies.clear()
    page = client.get(url, headers={'Authorization': 'Bearer ' + response.json()['token']})
    assert page.status_code == 200
    markup = page.text
    assert markup.index('data-editor-source') < markup.index('data-preview-output') < markup.index('data-image-upload')
    assert 'data-preview-toggle' in markup and 'name="sourceMarkdown"' in markup
