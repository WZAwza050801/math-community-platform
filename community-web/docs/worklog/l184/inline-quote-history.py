"""Compare this extension's projection on a read-only synthetic old database."""
import json
import os
import sqlite3
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root))
from site_app.textutil import _MARKDOWN, parse_blocks  # noqa: E402

path = Path(os.environ['TEMP']) / 'community-l184-attachment-audit-veasiuj4' / 'old.sqlite'
with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
    posts = db.execute("SELECT id, source_markdown FROM posts WHERE state='published' ORDER BY id").fetchall()
changed = []
for post_id, source in posts:
    _MARKDOWN.inline.ruler.disable('community_floor_quote')
    before = parse_blocks(source)
    _MARKDOWN.inline.ruler.enable('community_floor_quote')
    after = parse_blocks(source)
    if before != after:
        changed.append(post_id)
print(json.dumps({'publishedPosts': len(posts), 'changedIds': changed}))
if changed:
    raise SystemExit('Historical projection differs')
