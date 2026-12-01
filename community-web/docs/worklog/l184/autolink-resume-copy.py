"""Copy the earlier synthetic autolink fixture into a new disposable database."""
import sqlite3
import tempfile
from pathlib import Path

temp = Path(tempfile.gettempdir()).resolve()
source = temp / 'community-l184-autolink-v1.sqlite'
target = temp / 'community-l184-autolink-resume-v1.sqlite'
if not source.is_file() or source.resolve() != source or target.exists():
    raise SystemExit('Expected the original synthetic fixture and a new destination.')
with target.open('xb'):
    pass
with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as old, sqlite3.connect(target) as new:
    old.backup(new)
    if new.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise SystemExit('Fixture copy failed integrity check.')
print('Isolated fixture copy ready.')
