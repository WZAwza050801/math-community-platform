"""Seed only the already-created L184-AO demo database; never use a site database."""
import sqlite3
import tempfile
from pathlib import Path


expected = Path(tempfile.gettempdir()).resolve() / 'community-l184-private-list-v1.sqlite'
database = expected.resolve()
if not database.is_file() or database != expected:
    raise SystemExit('Start the isolated demo against the expected temp database first.')

with sqlite3.connect(database.as_uri() + '?mode=rw', uri=True) as db:
    if not db.execute("SELECT 1 FROM users WHERE forum_user_id='user-a'").fetchone():
        raise SystemExit('The isolated demo users are missing.')
    db.execute(
        'INSERT OR IGNORE INTO notifications(id,user_id,body,created_at,kind) VALUES (?,?,?,?,?)',
        ('private-fixture-1', 'user-a', 'PRIVATE-USER-A-NOTICE', '2026-11-29T08:00:00Z', 'legacy'),
    )
    db.execute(
        'INSERT OR IGNORE INTO community_follows(user_id,community_id,created_at) '
        'SELECT ?,community_id,? FROM topics WHERE id=102',
        ('user-a', '2026-11-29T08:00:00Z'),
    )
    if not db.execute('SELECT 1 FROM topics WHERE id=102').fetchone():
        raise SystemExit('The isolated demo topic is missing.')
print('Isolated private-list fixture ready.')
