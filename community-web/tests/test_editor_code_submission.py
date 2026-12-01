import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'indent-submission.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'indent-submission-isolated')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


def post_at(client, topic, number):
    response = client.get(f'/api/v1/discussions/{topic}')
    assert response.status_code == 200
    return next(post for post in response.json()['posts'] if post['postNumber'] == number)


def test_reply_preserves_indentation_and_matches_preview(client):
    author = login(client, 'qiao.bei@outside.example')
    source = '    print("$$x$$")\n    print("\\(y\\)")\n\n$$z$$\n'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': source}).json()
    payload = {'sourceMarkdown': source, 'intentId': 'indented-reply-01'}
    result = client.post('/api/v1/discussions/102/replies', headers=author, json=payload)
    assert result.status_code == 200 and result.json()['state'] == 'published'
    assert client.post('/api/v1/discussions/102/replies', headers=author, json=payload).json() == result.json()
    post = post_at(client, 102, result.json()['postNumber'])
    assert post['sourceMarkdown'] == source and post['blocks'] == preview['blocks']
    assert [block['type'] for block in post['blocks']] == ['code', 'formula']


def test_pending_topic_and_revision_preserve_indentation(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    original = '    original $$x$$\n'
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': 'Code test', 'sourceMarkdown': original,
        'intentId': 'indented-topic-01'})
    assert created.status_code == 200 and created.json()['state'] == 'pending'
    topic = created.json()['topicId']
    returned = client.post(f'/api/v1/staff/topics/{topic}/decision', headers=staff, json={
        'action': 'return', 'reason': 'Revise', 'expectedVersion': 1, 'intentId': 'indented-return-01'})
    assert returned.status_code == 200
    own = client.get('/api/v1/me/posts', headers=author).json()
    assert next(item for item in own['topics'] if item['topicId'] == topic)['sourceMarkdown'] == original
    revised = '    revised $$y$$\n    \\(z\\)\n'
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': revised}).json()
    result = client.post(f'/api/v1/discussions/{topic}/revisions', headers=author, json={
        'sourceMarkdown': revised, 'expectedVersion': 2, 'intentId': 'indented-revision-01'})
    assert result.status_code == 200
    approved = client.post(f'/api/v1/staff/topics/{topic}/decision', headers=staff, json={
        'action': 'approve', 'expectedVersion': 3, 'intentId': 'indented-approve-01'})
    assert approved.status_code == 200
    post = post_at(client, topic, 1)
    assert post['sourceMarkdown'] == revised and post['blocks'] == preview['blocks']
    assert post['blocks'][0]['type'] == 'code'


def test_correction_can_change_only_indentation_and_preserves_source(client):
    author = login(client, 'qiao.bei@outside.example')
    original = 'print("$$x$$")'
    result = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': original, 'intentId': 'indent-correction-post-01'})
    assert result.status_code == 200
    number = result.json()['postNumber']
    revised = '    ' + original
    preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': revised}).json()
    changed = client.post(f'/api/v1/discussions/102/posts/{number}/corrections', headers=author, json={
        'sourceMarkdown': revised, 'reason': 'Preserve code', 'expectedVersion': 1, 'intentId': 'indent-correction-01'})
    assert changed.status_code == 200 and changed.json()['state'] == 'published'
    post = post_at(client, 102, number)
    assert post['sourceMarkdown'] == revised and post['blocks'] == preview['blocks']
    assert post['blocks'][0]['type'] == 'code'


def test_whitespace_only_body_is_rejected(client):
    author = login(client, 'qiao.bei@outside.example')
    reply = client.post('/api/v1/discussions/102/replies', headers=author, json={
        'sourceMarkdown': '    \n\t', 'intentId': 'indent-empty-reply-01'})
    topic = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': 'Empty', 'sourceMarkdown': '    \n\t', 'intentId': 'indent-empty-topic-01'})
    assert reply.status_code >= 400 and topic.status_code >= 400
