"""Seed only the caller-specified isolated browser test database."""
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    for item in [
        (8001, '三十天样例', '2025-11-23T16:30:00Z', '2026-11-01T08:00:00Z'),
        (8002, '历史日期样例', '2024-11-24T15:59:00Z', '2020-01-01T00:00:00Z'),
    ]:
        db.execute("INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,"
                   "last_public_activity_at,views,views_known,reply_count,like_count,version) "
                   "VALUES (?,'nt',?,'user-a','published','public',?,?,1,1,1,1,1)", item)
