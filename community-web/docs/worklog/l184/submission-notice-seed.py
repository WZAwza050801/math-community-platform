"""Build an isolated review fixture through the application's actual endpoints."""
import os
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-submission-notice-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='submission-notice-isolated-fixture')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    def login(email):
        result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
        assert result.status_code == 200
        return {'Authorization': 'Bearer ' + result.json()['token']}
    author, staff = login('lin.an@campus.example'), login('s1@campus.example')
    for number in range(4):
        created = client.post('/api/v1/discussions', headers=author, json={
            'communityId': 'number-theory', 'title': f'合成退回主题 {number}',
            'sourceMarkdown': '合成正文', 'intentId': f'submission-notice-create-{number}'})
        assert created.status_code == 200, created.text
        result = client.post(f"/api/v1/staff/topics/{created.json()['topicId']}/decision", headers=staff, json={
            'action': 'return', 'reason': f'合成退回原因 {number}', 'expectedVersion': 1,
            'intentId': f'submission-notice-return-{number}'})
        assert result.status_code == 200, result.text
print(path)
