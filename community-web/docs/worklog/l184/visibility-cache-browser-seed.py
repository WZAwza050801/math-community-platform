"""Create a fresh browser fixture from the disposable long-thread sample."""
import os
import sqlite3
from pathlib import Path

folder = Path(os.environ['TEMP'])
source = folder / 'community-l184-visibility-cache-100-v1.sqlite'
destination = folder / 'community-l184-visibility-cache-browser-v1.sqlite'
if not source.is_file() or destination.exists():
    raise SystemExit('source missing or target already exists')
with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as origin, sqlite3.connect(destination) as db:
    origin.backup(db)
    db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=102 AND author_id='user-b'")
