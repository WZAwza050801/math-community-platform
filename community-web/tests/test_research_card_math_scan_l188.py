import sqlite3

import pytest

from scripts.research_card_math_scan_l188 import scan
from site_app.problem_editorial_store import digest


def test_scan_unlinked_cards_and_refuse_to_overwrite(tmp_path):
    site, output = tmp_path / 'site.sqlite', tmp_path / 'audit.sqlite'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT PRIMARY KEY, canonical_uid TEXT, statement TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,?)', [
            ('c1', None, r'Valid $x^2$.'),
            ('c2', None, r'Invalid $\unknowncommand{x}$.'),
            ('c3', 'p1', r'Linked $x$.'),
        ])
    result = scan(site, output, 1)
    assert result['examined'] == 2
    assert result['affected_records'] == 1
    with sqlite3.connect(output) as db:
        rows = db.execute('SELECT card_id,source_hash,rendered,fallbacks FROM card_math_scan ORDER BY card_id').fetchall()
        assert rows == [('c1', digest(r'Valid $x^2$.'), 1, 0),
                        ('c2', digest(r'Invalid $\unknowncommand{x}$.'), 0, 1)]
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    with pytest.raises(FileExistsError):
        scan(site, output)
    with pytest.raises(ValueError):
        scan(site, site)
    with sqlite3.connect(site) as db:
        assert db.execute('SELECT count(*) FROM research_cards').fetchone()[0] == 3
