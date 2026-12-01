import os
import sqlite3
from pathlib import Path

path = Path(os.environ['TEMP']) / 'community-l184-notification-mini-v1.sqlite'
with sqlite3.connect(path) as db:
    rows = db.execute("SELECT id, body FROM notifications WHERE id LIKE 'web-%'").fetchall()
    assert len(rows) == 4
    db.executemany('UPDATE notifications SET body=? WHERE id=?',
                   [('楼层更正审核有了结果。', row[0]) for row in rows])
print('verified four synthetic notification bodies')
