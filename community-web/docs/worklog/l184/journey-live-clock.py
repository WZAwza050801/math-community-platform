"""Use the normal live clock only in this card's explicitly named isolated fixture."""
import os
import sqlite3
from pathlib import Path

root = Path(os.environ['TEMP']).resolve()
path = (root / 'community-l184-journey-v1.sqlite').resolve(strict=True)
assert path.parent == root and path.name == 'community-l184-journey-v1.sqlite'
with sqlite3.connect(path) as db:
    old = db.execute("SELECT value FROM meta WHERE key='stats_as_of'").fetchone()
    assert old == ('2026-11-24T08:00:00Z',), old
    assert db.execute("SELECT value FROM meta WHERE key='identity_backend'").fetchone() == ('local-demo',)
    db.execute("DELETE FROM meta WHERE key='stats_as_of'")
    db.commit()
print('isolated fixture clock: fixed demo snapshot -> live UTC')
