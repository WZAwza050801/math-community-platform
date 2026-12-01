import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'attachments.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def test_public_floor_exposes_and_serves_only_its_synthetic_attachments(client):
    result = client.get('/api/v1/discussions/102?postNumber=3')
    assert result.headers['cache-control'] == 'no-store'
    floor = next(post for post in result.json()['posts'] if post['postNumber'] == 3)
    items = {item['id']: item for item in floor['attachments']}
    assert set(items) == {'demo-image-1', 'demo-pdf-1'}
    for key, signature, mime in [
        ('demo-image-1', b'\x89PNG\r\n\x1a\n', 'image/png'),
        ('demo-pdf-1', b'%PDF-', 'application/pdf'),
    ]:
        response = client.get(items[key]['contentPath'])
        assert response.status_code == 200
        assert response.content.startswith(signature)
        assert response.headers['content-type'].startswith(mime)
        assert response.headers['cache-control'] == 'no-store'
        assert response.headers['x-content-type-options'] == 'nosniff'
    page = client.get('/discussions/102?postNumber=3')
    assert page.headers['cache-control'] == 'no-store'
    assert 'demo-image-1' in page.text and 'demo-pdf-1' in page.text


@pytest.mark.parametrize('mode', ['community', 'topic', 'topic_withdrawn', 'floor', 'attachment'])
def test_withdrawn_or_private_parent_revokes_direct_attachment_access(client, mode):
    path = '/api/v1/attachments/demo-pdf-1/content'
    assert client.get(path).status_code == 200
    statements = {
        'community': "UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=102)",
        'topic': "UPDATE topics SET visibility='private' WHERE id=102",
        'topic_withdrawn': "UPDATE topics SET state='withdrawn' WHERE id=102",
        'floor': "UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=3",
        'attachment': "UPDATE attachments SET state='withdrawn' WHERE id='demo-pdf-1'",
    }
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute(statements[mode])
        db.commit()
    denied = client.get(path)
    assert denied.status_code == 404
    assert not denied.content.startswith(b'%PDF-')
    assert denied.headers['cache-control'] == 'no-store'
    assert 'demo-pdf-1' not in client.get('/api/v1/discussions/102').text
    assert 'demo-pdf-1' not in client.get('/discussions/102').text


def test_attachment_not_served_when_forum_visibility_cannot_be_checked(client):
    result = client.get('/api/v1/attachments/demo-pdf-1/content', headers={'X-Demo-Forum': 'down'})
    assert result.status_code == 503
    assert result.headers['cache-control'] == 'no-store'
    assert not result.content.startswith(b'%PDF-')
