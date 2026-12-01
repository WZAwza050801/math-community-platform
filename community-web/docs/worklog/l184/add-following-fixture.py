"""Add one synthetic public topic to the isolated L184 social fixture."""
import os
import sqlite3
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-social-v1.sqlite'
with sqlite3.connect(path) as db:
    db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
        last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind)
        SELECT 800, community_id, ?, ?, 'published', 'public', '2026-11-28T00:00:00Z',
        '2026-11-28T00:00:00Z', 0,1,0,0,1,'discussion' FROM topics WHERE id=102""",
        ('关注用户验收主题', 'user-b'))
