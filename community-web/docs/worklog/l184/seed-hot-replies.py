"""Seed only the caller-specified isolated browser test database."""
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    for number, state, count in [(100, 'published', 3), (101, 'published', 2),
                                 (102, 'pending', 4), (103, 'withdrawn', 4)]:
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                   "VALUES (?,102,?,'user-a',?,?, '2026-11-20T00:00:00Z',1)",
                   (980000 + number, number, f'热门回复验收样例{number}', state))
        for actor in ['user-a', 'user-b', 'user-s1', 'user-s2'][:count]:
            db.execute('INSERT INTO likes (user_id,topic_id,post_number) VALUES (?,102,?)', (actor, number))
