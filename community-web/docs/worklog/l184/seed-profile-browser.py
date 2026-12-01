"""Seed only the named disposable L184 profile database after the test server starts."""
import sqlite3
import tempfile
from pathlib import Path

path = Path(tempfile.gettempdir()) / 'community-l184-profile-v1.sqlite'
if not path.is_file():
    raise SystemExit('Start the isolated profile test server first.')
with sqlite3.connect(path) as conn:
    user = conn.execute("SELECT forum_user_id FROM users WHERE handle='qiao-bei'").fetchone()
    if not user or not conn.execute('SELECT 1 FROM topics WHERE id=102').fetchone():
        raise SystemExit('Expected isolated fixture is missing.')
    for number in range(2100, 2145):
        state = 'pending' if number == 2110 else 'withdrawn' if number == 2111 else 'published'
        conn.execute("INSERT OR IGNORE INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                     "VALUES (102,?,?,?,?,'2026-11-29T00:00:00Z',1)",
                     (number, user[0], '[replyview]隔离样本受限正文[/replyview]', state))
print(f'Prepared public, pending and withdrawn floors in {path.name}.')
