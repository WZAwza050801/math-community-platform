"""Seed the isolated L184-AQ demo database only."""
import sqlite3
import tempfile
from pathlib import Path

expected = Path(tempfile.gettempdir()).resolve() / 'community-l184-private-corrections-v1.sqlite'
database = expected.resolve()
if not database.is_file() or database != expected:
    raise SystemExit('Start the isolated demo against the expected temp database first.')

with sqlite3.connect(database.as_uri() + '?mode=rw', uri=True) as db:
    if not db.execute("SELECT 1 FROM users WHERE forum_user_id='user-a'").fetchone():
        raise SystemExit('The isolated demo user is missing.')
    post = db.execute('SELECT id FROM posts WHERE topic_id=102 AND post_number=3').fetchone()
    if post is None:
        raise SystemExit('The isolated demo floor is missing.')
    db.execute("UPDATE posts SET author_id='user-a' WHERE id=?", post)
    db.execute(
        'INSERT OR IGNORE INTO post_corrections(post_id,author_id,source_markdown,reason,expected_version,state,created_at) '
        'VALUES (?,?,?,?,?,?,?)',
        (post[0], 'user-a', 'PRIVATE-CORRECTION-SOURCE', 'PRIVATE-CORRECTION-REASON', 1,
         'pending', '2026-11-29T08:00:00Z'),
    )
print('Isolated private correction fixture ready.')
