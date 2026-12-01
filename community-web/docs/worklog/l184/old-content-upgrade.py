"""Upgrade an old synthetic database copy and verify published API/preview semantics."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
from fastapi.testclient import TestClient
from site_app.main import create_app

old = Path(sys.argv[1]).resolve()
folder = Path(tempfile.mkdtemp(prefix='community-l184-old-content-'))
copy = folder / 'upgraded.sqlite'
with sqlite3.connect(old.as_uri() + '?mode=ro', uri=True) as source, sqlite3.connect(copy) as dest:
    source.backup(dest)
    original = source.execute("SELECT topic_id,post_number,source_markdown FROM posts WHERE state='published'").fetchall()
os.environ.update(SITE_ENV='test', DEMO_FIXTURES='0', COMMUNITY_DB=str(copy), SESSION_SECRET='legacy-fixture-only')
expected = {(topic, number): text for topic, number, text in original}
checked = 0
with TestClient(create_app()) as client:
    for topic in sorted({topic for topic, _, _ in original}):
        response = client.get(f'/api/v1/discussions/{topic}')
        if response.status_code == 404:
            continue
        assert response.status_code == 200, response.text
        for post in response.json()['posts']:
            key = (topic, post['postNumber'])
            assert post['sourceMarkdown'] == expected[key], key
            preview = client.post('/api/v1/content/preview', json={'sourceMarkdown': expected[key]})
            assert preview.status_code == 200, key
            assert preview.json()['blocks'] == post['blocks'], key
            checked += 1
    with sqlite3.connect(copy) as conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not conn.execute('PRAGMA foreign_key_check').fetchall()
assert checked > 0
print(json.dumps({'oldPublicRows': len(original), 'publicApiPostsChecked': checked,
                  'previewBlocksMatch': True, 'databaseIntegrity': 'ok', 'copy': str(copy)}))
