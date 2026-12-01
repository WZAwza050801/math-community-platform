"""Create a new isolated database with a returned topic and pending reply."""
import os
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-posts-session-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='posts-session-browser-fixture-only')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    def headers(email):
        response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
        assert response.status_code == 200
        return {'Authorization': 'Bearer ' + response.json()['token']}

    author = headers('lin.an@campus.example')
    topic = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': 'PRIVATE-SUBMISSION-TITLE',
        'sourceMarkdown': 'PRIVATE-SUBMISSION-BODY', 'intentId': 'posts-session-fixture-01',
    })
    assert topic.status_code == 200
    topic_id = topic.json()['topicId']
    reply = client.post('/api/v1/discussions/105/replies', headers=author, json={
        'sourceMarkdown': 'PRIVATE-PENDING-REPLY', 'intentId': 'posts-session-reply-01',
    })
    assert reply.status_code == 200 and reply.json()['state'] == 'pending'
    staff = headers('s1@campus.example')
    returned = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'return', 'reason': 'PRIVATE-REVIEW-REASON', 'expectedVersion': 1,
        'intentId': 'posts-session-return-01',
    })
    assert returned.status_code == 200
print(path)
