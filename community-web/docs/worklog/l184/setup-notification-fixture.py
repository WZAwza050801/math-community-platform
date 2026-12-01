"""Prepare public and moderated discussions in a dedicated L184 test database."""
import os
import sqlite3
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-notifications-v2.sqlite'
if not path.is_file():
    raise SystemExit('Create the isolated fixture with make-long-thread.py first.')
with sqlite3.connect(path) as db:
    db.execute('PRAGMA foreign_keys=ON')
    db.execute("UPDATE communities SET reply_premod=1 WHERE id='nt'")
    db.execute("""INSERT INTO communities (id,slug,group_name,name,description,forum_category_id,visibility,
                topic_premod,reply_premod,pinned_topic_ids) VALUES ('notice-public','notice-public','合成测试',
                '通知测试','仅供隔离验收',990,'public',0,0,'[]')""")
    db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
                last_public_activity_at,views,views_known,reply_count,like_count,version)
                VALUES (800,'notice-public','公开通知样例','user-a','published','public',
                '2026-11-28T00:00:00Z','2026-11-28T00:00:00Z',0,1,0,0,1)""")
    db.execute("""INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version)
                VALUES (987654,800,1,'user-a','公开测试首楼','published','2026-11-28T00:00:00Z',1)""")
    db.execute("""INSERT INTO notifications (id,user_id,body,topic_id,post_number,created_at)
                VALUES ('legacy-pending-fixture','user-a','有人引用了你的楼层并提出质疑。',102,101,'2026-11-28T00:00:00Z')""")
