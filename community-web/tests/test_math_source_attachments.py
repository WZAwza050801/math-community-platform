import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.file_uploads import _IMAGES, _TEXT
from site_app.main import ROOT, create_app


SAMPLES = [
    ('proof.lean', '-- 中文证明\ntheorem one_eq_one : 1 = 1 := by rfl\n'.encode()),
    ('proof.v', b'Theorem identity : forall n : nat, n = n. Proof. reflexivity. Qed.\n'),
    ('Proof.agda', b'module Proof where\nopen import Agda.Builtin.Nat\n'),
    ('Proof.thy', b'theory Proof imports Main begin\nlemma "x = x" by simp\nend\n'),
    ('factor.sage', b'R.<x> = PolynomialRing(QQ)\nprint(factor(x^2 - 1))\n'),
    ('factor.wl', b'Factor[x^2 - 1]\n'),
    ('solver.f90', b'program solver\nprint *, 1 + 1\nend program solver\n'),
    ('references.BIB', '@article{sample, title={数学}}\n'.encode('gb18030')),
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'math-source.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'math-source-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND author_id='user-b'")
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


@pytest.mark.parametrize('name,data', SAMPLES)
def test_math_source_round_trip_and_reply_visibility(client, name, data):
    author = login(client, 'lin.an@campus.example')
    reader = login(client, 'qiao.bei@outside.example')
    staged = client.post('/api/v1/me/file-drafts/math-source-intent-01', params={'name': name},
                         headers={**author, 'Content-Type': 'application/octet-stream'}, content=data)
    assert staged.status_code == 200
    file = staged.json()
    assert file['name'] == name and file['mediaType'] == 'text/plain'
    draft_path = '/api/v1/me/file-drafts/' + file['attachmentId'] + '/content'
    assert client.get(draft_path, headers=reader).status_code == 404
    assert client.get(draft_path, headers=author).content == data
    path = '/api/v1/attachments/' + file['attachmentId'] + '/content'
    source = f'公开文字 [replyview]私有源码 [{name}]({path})[/replyview]'
    posted = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': source, 'intentId': 'math-source-publish-01', 'attachmentIds': [file['attachmentId']]})
    assert posted.status_code == 200
    number = posted.json()['postNumber']
    for headers in ({}, reader):
        body = client.get('/api/v1/discussions/102', headers=headers).json()
        floor = next(post for post in body['posts'] if post['postNumber'] == number)
        assert not floor['attachments'] and name not in str(floor) and file['attachmentId'] not in str(floor)
        assert client.get(path, headers=headers).status_code == 404
    response = client.get(path, headers=author)
    assert response.status_code == 200 and response.content == data
    assert response.headers['content-type'].startswith('text/plain')
    assert response.headers['content-disposition'].startswith('attachment;')
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['content-security-policy'] == 'sandbox'
    reply = client.post('/api/v1/discussions/102/replies', headers=reader,
                        json={'sourceMarkdown': '公开回复以阅读附件', 'intentId': 'math-source-unlock-01'})
    assert reply.status_code == 200
    assert client.get(path, headers=reader).content == data
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (reply.json()['postNumber'],))
    assert client.get(path, headers=reader).status_code == 404


def test_selector_accepts_exactly_the_server_formats():
    template = (ROOT / 'templates' / 'image_upload.html').read_text(encoding='utf-8')
    selected = set(re.search(r'accept="([^"]+)"', template).group(1).split(','))
    required = {'.lean', '.v', '.agda', '.thy', '.sage', '.wl', '.f90', '.bib'}
    assert required <= selected
    assert selected == set(_TEXT) | set(_IMAGES) | {'.pdf', '.docx', '.zip'}


def test_math_source_rejects_binary_and_unknown_suffix(client):
    author = login(client, 'lin.an@campus.example')
    for name, content, status in [('bad.lean', b'\x00bad', 422), ('bad.exe', b'text', 415)]:
        response = client.post('/api/v1/me/file-drafts/math-source-invalid-01', params={'name': name},
                               headers={**author, 'Content-Type': 'application/octet-stream'}, content=content)
        assert response.status_code == status
