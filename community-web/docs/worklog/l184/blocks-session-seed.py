"""Add a synthetic block to the isolated L184-BF demo database only."""
import sqlite3
import tempfile
from pathlib import Path

db_path = Path(tempfile.gettempdir()).resolve() / 'community-l184-blocks-session-v1.sqlite'
if not db_path.is_file():
    raise SystemExit('Start the isolated L184-BF demo first.')
with sqlite3.connect(db_path.as_uri() + '?mode=rw', uri=True) as db:
    if db.execute("SELECT count(*) FROM users WHERE forum_user_id IN ('user-a', 'user-b')").fetchone()[0] != 2:
        raise SystemExit('Expected fixture users missing.')
    db.execute("INSERT OR IGNORE INTO blocks(blocker_id, blocked_id) VALUES ('user-b', 'user-a')")
print('synthetic block ready')
