import sqlite3

import pytest

from site_app.problem_editorial_store import initialize, save_draft, get_article, snapshot


def make_source(path, statement='Original $x$.'):
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY, statement TEXT)')
        db.execute('INSERT INTO problems VALUES (?,?)', ('op-1', statement))


def test_draft_persists_across_snapshot_and_never_silently_survives_source_change(tmp_path):
    source, editorial, backup = (tmp_path / name for name in ('source.sqlite', 'editorial.sqlite', 'backup.sqlite'))
    make_source(source)
    assert initialize(source, editorial) == {'new': 1, 'changed': 0, 'missing': 0}
    with sqlite3.connect(editorial) as db:
        source_hash = db.execute('SELECT source_hash FROM editorial WHERE uid=?', ('op-1',)).fetchone()[0]
    markdown = '<!-- problem-markdown-v1 -->\n## A precise question\n\nOriginal $x$.'
    save_draft(editorial, 'op-1', source_hash, 'A precise question', markdown, 'example and source checked')
    snapshot(editorial, backup)
    assert get_article(backup, 'op-1', 'Original $x$.')['markdown'] == markdown
    assert get_article(backup, 'op-1', 'Changed $x$.') is None
    with sqlite3.connect(source) as db:
        db.execute('UPDATE problems SET statement=? WHERE problem_uid=?', ('Changed $x$.', 'op-1'))
    assert initialize(source, editorial) == {'new': 0, 'changed': 1, 'missing': 0}
    with sqlite3.connect(editorial) as db:
        state, saved = db.execute('SELECT status,markdown FROM editorial WHERE uid=?', ('op-1',)).fetchone()
    assert state == 'stale' and saved == markdown
    with pytest.raises(ValueError):
        save_draft(editorial, 'op-1', source_hash, 'Old', markdown, 'stale')


def test_refuses_unknown_uid_invalid_format_and_backup_overwrite(tmp_path):
    source, editorial = tmp_path / 'source.sqlite', tmp_path / 'editorial.sqlite'
    make_source(source)
    initialize(source, editorial)
    with sqlite3.connect(editorial) as db:
        source_hash = db.execute('SELECT source_hash FROM editorial').fetchone()[0]
    with pytest.raises(ValueError):
        save_draft(editorial, 'op-1', source_hash, 'Title', 'Unmarked text', 'test')
    with pytest.raises(ValueError):
        save_draft(editorial, 'missing', source_hash, 'Title', '<!-- problem-markdown-v1 -->\n## X', 'test')
    with pytest.raises(ValueError):
        snapshot(editorial, source)
    unrelated = tmp_path / 'unrelated.sqlite'
    with sqlite3.connect(unrelated) as db:
        db.execute('CREATE TABLE unrelated(content TEXT)')
    with pytest.raises(ValueError):
        initialize(source, unrelated)


def test_machine_draft_is_saved_but_not_visible_without_review(tmp_path):
    source, editorial = tmp_path / 'source.sqlite', tmp_path / 'editorial.sqlite'
    make_source(source)
    initialize(source, editorial)
    with sqlite3.connect(editorial) as db:
        source_hash = db.execute('SELECT source_hash FROM editorial').fetchone()[0]
    save_draft(editorial, 'op-1', source_hash, 'Machine title',
               '<!-- problem-markdown-v1 -->\n## Machine title\n\nDraft.', 'machine', status='pending_review')
    assert get_article(editorial, 'op-1', 'Original $x$.') is None
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT markdown,status FROM editorial').fetchone()[1] == 'pending_review'
