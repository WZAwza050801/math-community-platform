"""Create four independent published topics in a new isolated demo database."""
import os
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-journey-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='journey-isolated-fixture')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    def login(email):
        result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
        assert result.status_code == 200
        return {'Authorization': 'Bearer ' + result.json()['token']}
    author, staff = login('lin.an@campus.example'), login('s1@campus.example')
    for browser in ('chromium', 'firefox'):
        for width in (1100, 390):
            key = f'journey{browser}{width}'
            topic = client.post('/api/v1/discussions', headers=author, json={
                'communityId': 'homotopy', 'title': f'整链同调样例 {key}',
                'sourceMarkdown': f'公开源楼 {key}。 [replyview]仅公开回复后可读 {key}[/replyview]',
                'intentId': f'{key}-create'})
            assert topic.status_code == 200 and topic.json()['state'] == 'pending', topic.text
            decision = client.post(f"/api/v1/staff/topics/{topic.json()['topicId']}/decision", headers=staff, json={
                'action': 'approve', 'reason': '合成主题审核通过', 'expectedVersion': 1,
                'intentId': f'{key}-approve'})
            assert decision.status_code == 200, decision.text
            print(key, topic.json()['topicId'])
