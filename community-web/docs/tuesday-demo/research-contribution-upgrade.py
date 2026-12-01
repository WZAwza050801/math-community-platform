"""Compare a verified old site copy before/after initialization and an old read path."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess

from site_app.db import init_db
from site_app.research_backup_l188 import verify

ROOT = Path(__file__).resolve().parents[2]
source = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo/demo-restore-v2'
old_code = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v1/code'
target = Path(os.environ['RESEARCH_CONTRIBUTION_UPGRADE_RUN'])
verify(source)
target.mkdir(parents=True, exist_ok=False)
site = target / 'site.sqlite'
with closing(sqlite3.connect((source / 'site.sqlite').resolve().as_uri() + '?mode=ro', uri=True)) as original:
    with closing(sqlite3.connect(site)) as copy:
        original.backup(copy)


def old_reader_count():
    script = ("import sqlite3,sys; from site_app.read_api import _public_topics; "
              "c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); "
              "c.row_factory=sqlite3.Row; print(len(_public_topics(c)))")
    return int(subprocess.check_output([str(ROOT / '.venv/Scripts/python.exe'), '-c', script, site.as_posix()],
                                       cwd=old_code, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}, text=True))


def snapshot():
    with sqlite3.connect(site) as conn:
        data = {}
        for table in ('topics', 'posts'):
            digest = hashlib.sha256()
            count = 0
            for row in conn.execute(f'SELECT * FROM {table} ORDER BY id'):
                digest.update(repr(row).encode('utf-8'))
                digest.update(b'\n')
                count += 1
            data[table] = {'count': count, 'sha256': digest.hexdigest()}
        data['foreign_key_issues'] = len(list(conn.execute('PRAGMA foreign_key_check')))
        return data


before, old_before = snapshot(), old_reader_count()
init_db(site)
init_db(site)
after, old_after = snapshot(), old_reader_count()
assert before == after
assert old_before == old_after
with sqlite3.connect(site) as conn:
    assert conn.execute('SELECT COUNT(*) FROM topic_research_contributions').fetchone()[0] == 0
    assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    public_id = conn.execute("SELECT t.id FROM topics t JOIN communities c ON c.id=t.community_id "
                             "WHERE t.state='published' AND t.visibility='public' AND c.visibility='public' LIMIT 1").fetchone()[0]
    conn.execute("INSERT INTO topic_research_contributions(topic_id,kind) VALUES (?, 'attempt')", (public_id,))
old_after_classification = old_reader_count()
assert old_after_classification == old_before
result = {'source': 'verified-v53-restore-v2', 'before_equals_after': True,
          'old_reader_count_before': old_before, 'old_reader_count_after': old_after,
          'old_reader_count_with_synthetic_classification': old_after_classification,
          'topic_count': before['topics']['count'], 'post_count': before['posts']['count'],
          'foreign_key_issues_unchanged': before['foreign_key_issues'],
          'invented_classifications_after_upgrade': 0, 'integrity_check': 'ok'}
(target / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False))
