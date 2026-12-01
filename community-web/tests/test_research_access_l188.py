import importlib
import sqlite3

import pytest

from site_app.db import hash_password, init_db


def configure(tmp_path, monkeypatch):
    index = tmp_path / 'campus-index.sqlite'
    init_db(index)
    with sqlite3.connect(index) as db:
        db.executescript('''
          CREATE TABLE research_meta(uid TEXT PRIMARY KEY);
          INSERT INTO problems VALUES('p1','Private title','Private mathematical text','','pending_verification','overall',NULL,'[]');
        ''')
        for uid, eligible, verified, closed in [('campus', 1, 1, 0), ('external', 0, 1, 0),
                                                ('unverified', 1, 0, 0), ('closed', 1, 1, 1)]:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified,closed)
                          VALUES (?,?,?,?,?,?,?,?)''', (uid, uid, uid+'@example.edu',
                          hash_password('fixture-password', uid), uid, eligible, verified, closed))
            db.execute('INSERT INTO sessions VALUES(?,?,1,?,?)', (uid+'-session', uid, uid+'-csrf', '2999-01-01T00:00:00Z'))
    values = {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
              'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://campus.example.edu',
              'SESSION_SECRET': 'x' * 40}
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    for key in ('PROBLEM_EDITORIAL_DB', 'PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB'):
        monkeypatch.delenv(key, raising=False)
    import site_app.internal_archive as module
    return importlib.reload(module)


def test_campus_access_protects_all_research_paths_and_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    module = configure(tmp_path, monkeypatch)
    with TestClient(module.app, base_url='https://campus.example.edu') as client:
        for path in ('/', '/problems', '/problems/p1', '/search?q=Private', '/internal/cards', '/internal/editorial/p1'):
            response = client.get(path, follow_redirects=False)
            assert response.status_code == 303 and response.headers['location'].startswith('/login?')
            assert 'Private mathematical text' not in response.text
        assert client.get('/api/v1/problems').status_code == 401
        assert client.post('/internal/editorial/p1/review', data={'body': 'test'}).status_code == 401
        assert client.get('/login').status_code == 200
        assert client.get('/health/live').status_code == 200
        assert client.get('/static/problem-page.css').status_code == 200
        for token in ('external-session', 'unverified-session', 'closed-session'):
            client.cookies.set('session', token)
            assert client.get('/problems', follow_redirects=False).status_code == 403
        client.cookies.set('session', 'campus-session')
        assert client.get('/problems').status_code == 200
        assert client.get('/api/v1/problems').status_code == 200
        assert client.get('/problems', headers={'Host': 'attacker.example'}, follow_redirects=False).status_code == 403
        assert client.get('/problems', headers={'Host': 'campus.example.edu:444'}, follow_redirects=False).status_code == 403
        client.cookies.clear()
        response = client.post('/login', data={'email': 'campus@example.edu', 'password': 'fixture-password'}, follow_redirects=False)
        assert response.status_code == 303
        assert 'secure' in response.headers['set-cookie'].lower()
        assert response.headers['cache-control'] == 'private, no-store'
        assert client.get('/problems').status_code == 200


def test_campus_access_rejects_plain_http_even_with_spoofed_forwarding_header(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    module = configure(tmp_path, monkeypatch)
    with TestClient(module.app, base_url='http://campus.example.edu') as client:
        assert client.get('/login', follow_redirects=False).status_code == 403
        client.cookies.set('session', 'campus-session')
        response = client.get('/problems', headers={'X-Forwarded-Proto': 'https'}, follow_redirects=False)
        assert response.status_code == 403
        assert 'Private mathematical text' not in response.text


@pytest.mark.parametrize('key,value', [('PUBLIC_ORIGIN', 'http://campus.example.edu'),
                                      ('SESSION_SECRET', 'short'),
                                      ('PROBLEM_RESEARCH_ACCESS', 'loopback'),
                                      ('DEMO_FIXTURES', '1')])
def test_campus_access_refuses_unsafe_configuration(tmp_path, monkeypatch, key, value):
    module = configure(tmp_path, monkeypatch)
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        importlib.reload(module)
