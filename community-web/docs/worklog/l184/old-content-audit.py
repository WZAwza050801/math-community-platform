"""Compare old synthetic post semantics without changing either database or checkout."""
import importlib.util
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
baseline = root.parent / 'community-local-baseline'
revision = subprocess.check_output(['git', '-C', str(baseline), 'rev-parse', 'HEAD'], text=True).strip()
if revision != '7db30a2c172f414d4fcb95c7d9b2a6fa90bf2709':
    raise SystemExit('Baseline revision changed')
old_parser = baseline / 'community-web/site_app/textutil.py'
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('historical_textutil', old_parser)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
sys.path.insert(0, str(root))
from site_app.textutil import parse_blocks


def flatten(blocks):
    items = []
    for block in blocks:
        if block['type'] == 'paragraph':
            items.extend((i['type'], i['text'], i.get('href')) for i in block['inlines'])
        else:
            items.append((block['type'], block['text'], None))
    # Parsing may merge or split adjacent text without changing visible text.
    merged = []
    for kind, value, href in items:
        if kind == 'text' and merged and merged[-1][0] == 'text':
            merged[-1] = ('text', merged[-1][1] + value, None)
        else:
            merged.append((kind, value, href))
    return merged


db = Path(sys.argv[1]).resolve()
with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True) as conn:
    posts = conn.execute("SELECT id, source_markdown FROM posts WHERE state='published' ORDER BY id").fetchall()
changes = []
for post_id, source in posts:
    before, after = flatten(old.parse_blocks(source)), flatten(parse_blocks(source))
    if before != after:
        changes.append({'id': post_id, 'before': before, 'after': after})
print(json.dumps({'baseline': revision, 'publishedPosts': len(posts), 'changed': changes}, ensure_ascii=False, indent=2))
