"""Create a fresh isolated database with real correction-review events."""
import os
import sqlite3
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-notification-target-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='notification-target-browser-fixture')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    with sqlite3.connect(path) as db:
        db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND post_number=3")
        db.execute("UPDATE communities SET reply_premod=1 WHERE id=(SELECT community_id FROM topics WHERE id=102)")
    def headers(email):
        response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
        assert response.status_code == 200
        return {'Authorization': 'Bearer ' + response.json()['token']}

    author, staff = headers('lin.an@campus.example'), headers('s1@campus.example')
    for number in range(4):
        pending = client.post('/api/v1/discussions/102/posts/3/corrections', headers=author, json={
            'sourceMarkdown': f'合成更正 {number}', 'reason': '补充假设', 'expectedVersion': 1,
            'intentId': f'notice-target-correction-{number}',
        })
        assert pending.status_code == 200 and pending.json()['state'] == 'pending'
        correction = pending.json()['correctionId']
        decision = client.post(f'/api/v1/staff/corrections/{correction}/decision', headers=staff, json={
            'action': 'return', 'reason': f'合成审核说明 {number}', 'intentId': f'notice-target-review-{number}',
        })
        assert decision.status_code == 200 and decision.json()['state'] == 'returned'
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) VALUES "
                   "('legacy-correction','user-a','楼层更正审核有了结果。',102,3,'2026-01-01T00:00:00Z','review')")
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) VALUES "
                   "('topic-review','user-a','主题审核有了结果。',102,1,'2026-01-02T00:00:00Z','review')")
print(path)
