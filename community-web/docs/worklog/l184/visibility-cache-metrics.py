"""Measure repeatable isolated long-thread permission projections."""
import hashlib
import json
import os
import sqlite3
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from site_app.discussion_window import discussion_window
from site_app.read_api import discussion_detail


def main():
    label = sys.argv[1]
    if label not in {'before', 'after'}:
        raise SystemExit('expected before or after')
    output = Path(__file__).with_name(f'visibility-cache-{label}.json')
    if output.exists():
        raise SystemExit('measurement output already exists')
    results = []
    for size in (100, 1000):
        seed = Path(os.environ['TEMP']) / f'community-l184-thread-{size}-final-v1.sqlite'
        db = Path(os.environ['TEMP']) / f'community-l184-visibility-cache-{size}-v1.sqlite'
        if not db.exists():
            if label != 'before':
                raise SystemExit('missing prior isolated measurement database')
            with sqlite3.connect(seed.as_uri() + '?mode=ro', uri=True) as source, sqlite3.connect(db) as dest:
                source.backup(dest)
                dest.execute("""UPDATE posts SET author_id='user-a',
                    source_markdown='[replyview]RESTRICTED-' || post_number || '[/replyview] visible',
                    quote_topic_id=NULL, quote_post_number=NULL, quote_excerpt=NULL, quote_source_version=NULL
                    WHERE topic_id=102 AND state='published'""")
                dest.execute("UPDATE posts SET author_id='user-b',source_markdown='public reply' WHERE topic_id=102 AND post_number=2")
        with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True) as conn:
            conn.row_factory = sqlite3.Row
            for handle in ('qiao-bei', 'wei-wei', 'lin-an', 'shen-yi'):
                viewer = conn.execute('SELECT * FROM users WHERE handle=?', (handle,)).fetchone()
                for window in (False, True):
                    samples, query_counts, permission_counts = [], [], []
                    digests = set()
                    for _ in range(5):
                        statements = []
                        conn.set_trace_callback(statements.append)
                        conn.execute('BEGIN')
                        start = time.perf_counter()
                        if window:
                            result = discussion_window(conn, 'http://127.0.0.1', 102, post_number=50, limit=50, viewer=viewer)
                        else:
                            result = discussion_detail(conn, 'http://127.0.0.1', 102, post_number=None, forum_ok=True, viewer=viewer)
                        samples.append((time.perf_counter() - start) * 1000)
                        conn.rollback()
                        conn.set_trace_callback(None)
                        query_counts.append(len(statements) - 2)
                        permission_counts.append(sum('SELECT 1 FROM posts WHERE topic_id=' in query for query in statements))
                        raw = json.dumps(result, ensure_ascii=True, sort_keys=True).encode()
                        digests.add(hashlib.sha256(raw).hexdigest())
                    assert len(digests) == 1 and len(set(permission_counts)) == 1
                    results.append({'size': size, 'viewer': handle, 'window': window, 'floors': len(result['posts']),
                                    'permissionQueries': permission_counts[0], 'allQueries': query_counts[0],
                                    'medianMs': round(statistics.median(samples), 3), 'digest': digests.pop()})
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
