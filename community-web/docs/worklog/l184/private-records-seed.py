"""Seed only the already-created L184-AP temporary demo database."""
import sqlite3
import tempfile
from pathlib import Path

expected = Path(tempfile.gettempdir()).resolve() / 'community-l184-private-records-v1.sqlite'
database = expected.resolve()
if not database.is_file() or database != expected:
    raise SystemExit('Start the isolated demo against the expected temp database first.')

with sqlite3.connect(database.as_uri() + '?mode=rw', uri=True) as db:
    if not db.execute("SELECT 1 FROM users WHERE forum_user_id='user-a'").fetchone():
        raise SystemExit('The isolated demo users are missing.')
    if not db.execute('SELECT 1 FROM topics WHERE id=102').fetchone():
        raise SystemExit('The isolated demo topic is missing.')
    db.execute(
        'INSERT OR IGNORE INTO reports(id,reporter_id,topic_id,post_number,rule_code,note,state,version,intent_id,created_at) '
        'VALUES (?,?,?,?,?,?,?,?,?,?)',
        ('rp-private-fixture', 'user-a', 102, 2, 'abuse', 'synthetic private report', 'processing', 1,
         'private-records-report', '2026-11-29T08:00:00Z'),
    )
    db.execute(
        'INSERT OR IGNORE INTO topic_moderation_actions(topic_id,actor_id,action,reason,version_before,version_after,'
        'intent_id,created_at,subject_user_id) VALUES (?,?,?,?,?,?,?,?,?)',
        (102, 'fixture-staff', 'withdraw_topic', 'PRIVATE-MODERATION-REASON', 1, 2,
         'private-records-action', '2026-11-29T08:01:00Z', 'user-a'),
    )
print('Isolated private records fixture ready.')
