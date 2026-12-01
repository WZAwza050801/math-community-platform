"""Alternate cached/uncached reads against the same disposable database."""
import hashlib
import json
import os
import sqlite3
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import site_app.inline_quotes as inline_quotes
import site_app.read_api as read_api
from site_app.reply_visibility import can_reveal


def without_cache(conn, viewer, topic, author, **_):
    return can_reveal(conn, viewer, topic, author)


def main():
    output = Path(__file__).with_name('visibility-cache-paired.json')
    if output.exists():
        raise SystemExit('paired output already exists')
    path = Path(os.environ['TEMP']) / 'community-l184-visibility-cache-1000-v1.sqlite'
    durations = {'uncached': [], 'cached': []}
    queries, digests = {}, {}
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        viewer = db.execute("SELECT * FROM users WHERE handle='wei-wei'").fetchone()
        for index in range(24):
            order = ('uncached', 'cached') if index % 2 == 0 else ('cached', 'uncached')
            for mode in order:
                selected = without_cache if mode == 'uncached' else can_reveal
                read_api.can_reveal = inline_quotes.can_reveal = selected
                statements = []
                db.set_trace_callback(statements.append)
                db.execute('BEGIN')
                start = time.perf_counter()
                result = read_api.discussion_detail(db, 'http://127.0.0.1', 102,
                                                    post_number=None, forum_ok=True, viewer=viewer)
                elapsed = (time.perf_counter() - start) * 1000
                db.rollback()
                db.set_trace_callback(None)
                if index >= 4:
                    durations[mode].append(elapsed)
                queries[mode] = sum('SELECT 1 FROM posts WHERE topic_id=' in statement for statement in statements)
                digests[mode] = hashlib.sha256(json.dumps(result, ensure_ascii=True, sort_keys=True).encode()).hexdigest()
    assert digests['uncached'] == digests['cached']
    summary = {mode: {'medianMs': round(statistics.median(values), 3),
                      'minMs': round(min(values), 3), 'maxMs': round(max(values), 3),
                      'permissionQueries': queries[mode]} for mode, values in durations.items()}
    summary['digest'] = digests['cached']
    output.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
