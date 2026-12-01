"""Seed only the disposable L184-BO browser database."""
import os
import sqlite3
from pathlib import Path

db_path = Path(os.environ['TEMP']) / 'community-l184-discussion-guard-v1.sqlite'
if not db_path.is_file():
    raise SystemExit('Disposable guard database is missing')
with sqlite3.connect(db_path) as db:
    assert db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102 AND post_number=200').fetchone()[0] == 0
    db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND author_id='user-b'")
    db.execute("UPDATE posts SET source_markdown='[replyview]GUARD-BROWSER-SECRET[/replyview] public text' WHERE topic_id=102 AND post_number=3")
    db.execute("""INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,
               quote_topic_id,quote_post_number,quote_excerpt,quote_source_version,version)
               VALUES (102,200,'user-a',':floor[102:3:1]:','published','2026-11-28',102,3,
                       'GUARD-BROWSER-SECRET',1,1)""")
