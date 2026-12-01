import sqlite3

import pytest

from scripts.research_title_math_scan_l188 import scan
from site_app.problem_editorial_store import digest


def setup_databases(tmp_path):
    site, editorial = tmp_path / 'site.sqlite', tmp_path / 'editorial.sqlite'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT, title TEXT, statement TEXT)')
        db.execute('CREATE TABLE research_meta(uid TEXT)')
        db.executemany('INSERT INTO problems VALUES(?,?,?)', [
            ('a', r'Source $x$', 'original a'),
            ('b', r'Source $\Unknown$', 'original b'),
            ('c', r'Source $z$', 'original c'),
        ])
        db.executemany('INSERT INTO research_meta VALUES(?)', [('a',), ('b',), ('c',)])
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TABLE editorial(uid TEXT,revision INTEGER,title TEXT,source_hash TEXT,
                    draft_source_hash TEXT,status TEXT,in_source INTEGER,provenance TEXT)''')
        db.executemany('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?)', [
            ('a', 2, r'Reading $\BadMacro$', digest('original a'), digest('original a'), 'pending_review', 1, '{}'),
            ('b', 4, r'Reading $y$', 'stale', 'stale', 'pending_review', 1, '{}'),
        ])
    return site, editorial


def test_scans_source_and_only_current_visible_reading_titles(tmp_path):
    site, editorial = setup_databases(tmp_path)
    output = tmp_path / 'scan.sqlite'
    result = scan(site, editorial, output, batch_size=2)
    assert result['problems'] == 3
    assert result['reading_titles'] == 1
    assert result['source_mismatch'] == 1
    assert result['visible_affected'] == 2
    with sqlite3.connect(output) as db:
        rows = db.execute('SELECT uid, kind, selected, fallbacks FROM title_math_scan ORDER BY uid,kind').fetchall()
        assert rows == [('a', 'reading', 1, 1), ('a', 'source', 0, 0),
                        ('b', 'source', 1, 1), ('c', 'source', 1, 0)]
        assert db.execute('SELECT count(*) FROM scan_manifest').fetchone()[0] == 1


def test_scan_never_overwrites_or_accepts_invalid_batch(tmp_path):
    site, editorial = setup_databases(tmp_path)
    output = tmp_path / 'existing.sqlite'
    output.write_bytes(b'preserve')
    with pytest.raises(FileExistsError):
        scan(site, editorial, output)
    assert output.read_bytes() == b'preserve'
    with pytest.raises(ValueError):
        scan(site, editorial, tmp_path / 'other.sqlite', batch_size=0)


def test_newline_damaged_machine_title_does_not_become_visible_choice(tmp_path):
    site, editorial = setup_databases(tmp_path)
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET title=?,provenance=? WHERE uid='a'",
                   ('Title $\nu$', '{"kind":"machine_rewrite"}'))
    output = tmp_path / 'scan.sqlite'
    scan(site, editorial, output)
    with sqlite3.connect(output) as db:
        assert db.execute("SELECT kind,selected FROM title_math_scan WHERE uid='a' ORDER BY kind").fetchall() == [('reading', 0), ('source', 1)]
