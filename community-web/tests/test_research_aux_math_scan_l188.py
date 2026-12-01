import sqlite3

import pytest

from scripts.research_aux_math_scan_l188 import analyze, write_audit_db


def test_scans_only_nonempty_variant_without_changing_source(tmp_path):
    path = tmp_path / 'index.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE research_meta(uid TEXT PRIMARY KEY, variant TEXT)')
        db.executemany('INSERT INTO research_meta VALUES (?,?)', [
            ('good', r'Good $x^2$'), ('bad', r'Bad $\unknownxyz{x}$'), ('empty', '  '), ('null', None)])
    before = path.read_bytes()
    report = analyze(path, batch_size=1)
    assert (report['examined'], report['affected_records'], report['fallbacks']) == (2, 1, 1)
    assert report['issues'][0]['uid'] == 'bad'
    assert report['issues'][0]['field'] == 'research_meta.variant'
    assert 'variant' not in report['issues'][0]
    assert path.read_bytes() == before
    audit = tmp_path / 'audit.sqlite'
    write_audit_db(report, audit)
    with sqlite3.connect(audit) as db:
        assert db.execute('SELECT uid,fallbacks FROM variant_math_issue').fetchall() == [('bad', 1)]
        assert db.execute('SELECT count(*) FROM variant_math_scan').fetchone()[0] == 2
        assert db.execute('SELECT renderer_sha256 FROM scan_manifest').fetchone()[0] == report['renderer_sha256']
    with pytest.raises(FileExistsError):
        write_audit_db(report, audit)


def test_rejects_invalid_batch_size(tmp_path):
    with pytest.raises(ValueError):
        analyze(tmp_path / 'not-opened.sqlite', batch_size=0)
