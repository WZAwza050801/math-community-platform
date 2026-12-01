"""Build a new isolated data set; never overwrite an existing database."""
import os
import sqlite3
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-social-focus-v1.sqlite'
path.touch(exist_ok=False)
os.environ.update(SITE_ENV='test', COMMUNITY_DB=str(path), DEMO_FIXTURES='1',
                  SESSION_SECRET='l184-social-focus-fixture-only')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    response = client.post('/api/v1/auth/login', json={
        'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    assert response.status_code == 200
    assert client.get('/api/v1/me/bookmark-groups').status_code == 200
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO user_follows VALUES ('user-a','user-b','2026-01-01')")
        for i in range(25):
            topic = 9300 + i
            db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind)
                VALUES (?,'nt',?,'user-b','published','public','2026-11-28T00:00:00Z',
                '2026-11-28T00:00:00Z',0,1,0,0,1,'discussion')""", (topic, f'键盘验收 {topic}'))
            db.execute("INSERT INTO topic_bookmarks VALUES ('user-a',?,'default','2026-11-28T00:00:00Z')", (topic,))
print(path)
