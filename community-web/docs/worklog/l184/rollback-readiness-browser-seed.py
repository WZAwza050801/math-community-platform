"""Prepare browser comparison from the existing isolated rollback rehearsal only."""
import json
import sqlite3
import subprocess
import tarfile
import tempfile
from pathlib import Path

web = Path(__file__).resolve().parents[3]
baseline = web.parent / 'community-local-baseline'
record = json.loads((web / 'docs/worklog/l184/rollback-readiness-isolation.json').read_text(encoding='utf-8-sig'))
source = Path(record['folder']).resolve()
temp = Path(tempfile.gettempdir()).resolve()
if source.parent != temp or not source.name.startswith('community-l184-rollback-isolation-'):
    raise SystemExit('Unexpected rehearsal path')
revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=baseline, text=True).strip()
if revision != '7db30a2c172f414d4fcb95c7d9b2a6fa90bf2709':
    raise SystemExit('Unexpected old revision')
root = Path(tempfile.mkdtemp(prefix='community-l184-rollback-browser-'))
for name, src in [('new.sqlite', 'upgraded.sqlite'), ('old.sqlite', 'upgraded.sqlite'), ('old-before.sqlite', 'before.sqlite')]:
    source_db = source / src
    with sqlite3.connect(source_db.as_uri() + '?mode=ro', uri=True) as old, sqlite3.connect(root / name) as new:
        old.backup(new)
number = int(record['newPostNumber'])
with sqlite3.connect((root / 'new.sqlite').as_uri() + '?mode=ro', uri=True) as db:
    row = db.execute('SELECT id FROM attachments WHERE topic_id=102 AND post_number=?', (number,)).fetchone()
    quote = db.execute('SELECT post_number FROM posts WHERE topic_id=102 AND quote_post_number=?', (number,)).fetchone()
    if row is None or quote is None:
        raise SystemExit('Synthetic attachment or quote missing')
    file_id, quote_number = row[0], quote[0]
archive = root / 'old.tar'
with archive.open('wb') as output:
    subprocess.run(['git', 'archive', '--format=tar', revision, 'community-web/site_app'], cwd=baseline, stdout=output, check=True)
with tarfile.open(archive) as bundle:
    bundle.extractall(root / 'old-code', filter='data')
print(json.dumps({'root': str(root), 'oldWeb': str(root / 'old-code/community-web'),
                  'post': number, 'quote': quote_number, 'attachment': file_id, 'oldRevision': revision}))
