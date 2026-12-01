"""Seed only this card's disposable local browser-test database."""
import os
import sqlite3
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-inline-quote-v1.sqlite'
with sqlite3.connect(f'{path.as_uri()}?mode=rw', uri=True) as db:
    assert db.execute('SELECT count(*) FROM posts WHERE topic_id=102 AND post_number IN (2,3)').fetchone()[0] == 2
    db.execute("UPDATE posts SET source_markdown='PUBLIC-QUOTE-TWO',state='published',version=1 "
               "WHERE topic_id=102 AND post_number=2")
    db.execute("UPDATE posts SET source_markdown='[replyview]BROWSER-SECRET-QUOTE[/replyview]', "
               "author_id='user-b',state='published',version=1 WHERE topic_id=102 AND post_number=3")
    db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number>1 AND author_id='user-u'")
