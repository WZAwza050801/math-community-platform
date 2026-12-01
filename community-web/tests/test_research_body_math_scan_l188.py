import sqlite3

import pytest

from scripts.research_body_math_scan_l188 import scan
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest


def test_body_scan_binds_renderer_source_and_current_draft(tmp_path):
    site, editorial, output = (tmp_path / name for name in ('site.db', 'editorial.db', 'audit.db'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY, statement TEXT)')
        db.executemany('INSERT INTO problems VALUES(?,?)', [('good', 'source'), ('bad', 'other'), ('stale', 'new')])
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TABLE editorial(uid TEXT, revision INTEGER, markdown TEXT, source_hash TEXT,
                   draft_source_hash TEXT, status TEXT, in_source INTEGER)''')
        db.executemany('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)', [
            ('good', 1, r'Good $x^2$', digest('source'), digest('source'), 'pending_review', 1),
            ('bad', 2, r'Bad $\unknownxyz{x}$', digest('other'), digest('other'), 'pending_review', 1),
            ('stale', 1, '$x$', digest('old'), digest('old'), 'pending_review', 1)])
    report = scan(site, editorial, output, batch_size=1)
    assert (report['examined'], report['excluded_source_mismatch'], report['affected_records']) == (2, 1, 1)
    with sqlite3.connect(output) as db:
        rows = db.execute('SELECT uid, revision, source_hash, draft_sha256, fallbacks FROM body_math_scan ORDER BY uid').fetchall()
        assert rows == [('bad', 2, digest('other'), digest(r'Bad $\unknownxyz{x}$'), 1),
                        ('good', 1, digest('source'), digest(r'Good $x^2$'), 0)]
        assert db.execute('SELECT renderer_sha256 FROM scan_manifest').fetchone()[0] == report['renderer_sha256']
    with pytest.raises(FileExistsError):
        scan(site, editorial, output, batch_size=1)


def test_scanner_matches_browser_newline_normalization():
    audit = render_many([('p1', 1, 'Value $x\ry$ remains source text.')])['p1']
    assert audit['rendered'] == 0
    assert audit['warning'] is True


def test_scanner_checks_formulas_in_structured_heading():
    text = '<!-- problem-markdown-v1 -->\n## Title $\\unknownxyz{x}$\n\nPlain text.'
    audit = render_many([('p1', 1, text)])['p1']
    assert audit['fallbacks'] == 1
    assert audit['warning'] is True


def test_scanner_handles_math_norm_bars_and_flags_unsupported_text_glyphs():
    source = '$‖x‖_2$'
    audit = render_many([('norm', 1, source), ('text', 1, r'$\text{‖}$')])
    assert audit['norm']['warning'] is False and audit['norm']['fallbacks'] == 0
    assert audit['norm']['observed_formulas'] == ['‖x‖_2']
    assert audit['text']['fallbacks'] == 0 and audit['text']['warning'] is True
