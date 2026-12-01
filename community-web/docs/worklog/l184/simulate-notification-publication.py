"""Simulate a review transition only in the named L184 fixture; this is not a review service."""
import os
import sys
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-notifications-v2.sqlite'
if not path.is_file():
    raise SystemExit('The dedicated L184 synthetic notification fixture is required.')
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from site_app.db import connect
from site_app.publication_notifications import emit_reply_notifications

with connect(path) as db:
    db.execute('BEGIN IMMEDIATE')
    post = db.execute("SELECT id FROM posts WHERE topic_id=102 AND post_number=101 AND state='pending'").fetchone()
    if post is None:
        raise SystemExit('Fixture is not in its original pending state; no changes made.')
    db.execute("UPDATE posts SET state='published', quote_topic_id=102, quote_post_number=3 WHERE id=?", (post['id'],))
    emitted = emit_reply_notifications(db, post['id'])
    repeated = emit_reply_notifications(db, post['id'])
    rows = db.execute("SELECT id,kind,event_key FROM notifications WHERE user_id='user-a' AND topic_id=102 AND post_number=101").fetchall()
    if emitted != 1 or repeated != 0 or len(rows) != 1 or rows[0]['id'] != 'legacy-pending-fixture':
        raise RuntimeError('The synthetic publication did not reuse the legacy event once.')
    print('simulated_publication=1 reused_legacy=1 duplicate_on_replay=0')
