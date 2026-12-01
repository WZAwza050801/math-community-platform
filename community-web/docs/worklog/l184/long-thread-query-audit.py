"""Measure guest window reads in isolated fixture databases (does not mutate them)."""
import json
import os
import sqlite3
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from site_app.discussion_window import discussion_window


def main():
    results = []
    for total in (100, 1000):
        db = Path(os.environ['TEMP']) / f'community-l184-thread-{total}-final-v1.sqlite'
        conn = sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        for target in (50, 70):
            for limit in (1, 20, 50):
                durations, counts, projections = [], [], []
                for _ in range(20):
                    sql = []
                    conn.set_trace_callback(sql.append)
                    started = time.perf_counter()
                    result = discussion_window(conn, 'http://127.0.0.1', 102,
                                               post_number=target, limit=limit)
                    durations.append((time.perf_counter() - started) * 1000)
                    conn.set_trace_callback(None)
                    counts.append(len(sql))
                    projections.extend(q for q in sql if 'FROM attachments' in q)
                    assert len(result['posts']) <= limit
                    assert '合成的受限正文' not in str(result)
                assert len(set(counts)) == 1
                assert all('length(content)' in q.lower() and 'select *' not in q.lower() for q in projections)
                results.append({'total': total, 'target': target, 'limit': limit,
                                'rows': len(result['posts']), 'statements': counts[0],
                                'attachmentQueries': len(projections) // 20,
                                'medianMs': round(statistics.median(durations), 3),
                                'minMs': round(min(durations), 3), 'maxMs': round(max(durations), 3)})
        conn.close()
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
