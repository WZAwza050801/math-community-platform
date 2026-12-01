"""Isolated browser fixture made through actual submission and approval endpoints."""
import os
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-reply-notice-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='reply-notice-isolated-fixture')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    def login(email):
        result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
        assert result.status_code == 200
        return {'Authorization': 'Bearer ' + result.json()['token']}
    author, staff = login('qiao.bei@outside.example'), login('s1@campus.example')
    for number in range(20):
        topic = client.post('/api/v1/discussions', headers=author, json={
            'communityId': 'number-theory', 'title': f'合成主题 {number}', 'sourceMarkdown': '合成主题正文',
            'intentId': f'reply-notice-topic-{number:02d}'})
        assert topic.status_code == 200, topic.text
    for number in range(4):
        posted = client.post('/api/v1/discussions/105/replies', headers=author, json={
            'sourceMarkdown': f'审核通过的合成回复 {number}', 'intentId': f'reply-notice-post-{number}'})
        assert posted.status_code == 200 and posted.json()['state'] == 'pending', posted.text
        reply = posted.json()
        approved = client.post(f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/approve", headers=staff, json={
            'expectedPostVersion': reply['version'], 'reason': '合成审核通过', 'intentId': f'reply-notice-approve-{number}'})
        assert approved.status_code == 200, approved.text
print(path)
