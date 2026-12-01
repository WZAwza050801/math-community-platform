import sqlite3

import pytest

from site_app.db import FTS, SCHEMA, connect, init_db, seed_demo


def test_new_and_legacy_database_upgrade_is_idempotent(tmp_path):
    new_db = tmp_path / 'new.sqlite'
    init_db(new_db)
    with connect(new_db) as db:
        assert db.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert {row['name'] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")} >= {
            'community_follows', 'user_follows', 'bookmark_groups', 'topic_bookmarks'}

    legacy = tmp_path / 'legacy.sqlite'
    with connect(legacy) as db:
        db.executescript(SCHEMA)
        db.executescript(FTS)
        seed_demo(db)
        original = tuple(db.execute('SELECT title, state, visibility FROM topics WHERE id=102').fetchone())
        assert db.execute("SELECT name FROM sqlite_master WHERE name='bookmark_groups'").fetchone() is None
    init_db(legacy)
    with connect(legacy) as db:
        db.execute("INSERT INTO bookmark_groups VALUES ('user-a','default','默认','默认','2026-01-01')")
        db.execute("INSERT INTO topic_bookmarks VALUES ('user-a',102,'default','2026-01-01')")
        db.execute("INSERT INTO community_follows VALUES ('user-a','nt','2026-01-01')")
        db.execute("INSERT INTO user_follows VALUES ('user-a','user-b','2026-01-01')")
    init_db(legacy)
    with connect(legacy) as db:
        assert tuple(db.execute('SELECT title, state, visibility FROM topics WHERE id=102').fetchone()) == original
        assert db.execute('SELECT COUNT(*) FROM topic_bookmarks').fetchone()[0] == 1
        assert db.execute('SELECT COUNT(*) FROM community_follows').fetchone()[0] == 1
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        seed_demo(db, reset=True)
        assert db.execute('SELECT COUNT(*) FROM topic_bookmarks').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM users').fetchone()[0] > 0
        assert not db.execute('PRAGMA foreign_key_check').fetchall()


def test_foreign_keys_prevent_cross_account_group_and_self_follow(tmp_path):
    path = tmp_path / 'social.sqlite'
    init_db(path)
    with connect(path) as db:
        seed_demo(db)
        db.execute("INSERT INTO bookmark_groups VALUES ('user-a','private','个人','个人','2026-01-01')")
        db.execute("INSERT INTO bookmark_groups VALUES ('user-b','default','默认','默认','2026-01-01')")
        db.commit()
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO topic_bookmarks VALUES ('user-b',102,'private','2026-01-01')")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO user_follows VALUES ('user-a','user-a','2026-01-01')")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO bookmark_groups VALUES ('user-a','another','个人','个人','2026-01-02')")
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
