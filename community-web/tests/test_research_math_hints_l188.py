import sqlite3
import subprocess
import sys
from pathlib import Path

from site_app.research_math_hints_l188 import FORMAT, flags, manifest_matches, rules_sha256


def test_unmarked_expression_is_a_hint_but_delimited_expression_is_not():
    header = '<!-- problem-markdown-v1 -->\n## Example\n\n'
    assert flags(header + 'Let x_1 = 2.') == (1, 0, 0)
    assert flags(header + r'Let $x_1 = 2$.') == (0, 0, 0)


def test_doubled_slash_is_ambiguous_not_assumed_to_be_a_failure():
    header = '<!-- problem-markdown-v1 -->\n## Example\n\n'
    assert flags(header + r'$x + \\lambda$') == (0, 1, 0)
    assert flags(header + r'$x \\ y$') == (0, 0, 0)


def test_code_or_unclosed_formula_is_reported_unscannable():
    assert flags('A `code` fragment and x_1.') == (0, 0, 1)
    assert flags('Unclosed $x_1') == (0, 0, 1)


def test_old_or_mismatched_scan_is_not_treated_as_current():
    with sqlite3.connect(':memory:') as db:
        assert not manifest_matches(db)
        db.execute('CREATE TABLE hint_scan_manifest(format TEXT,rules_sha256 TEXT)')
        db.execute('INSERT INTO hint_scan_manifest VALUES(?,?)', (FORMAT, 'old'))
        assert not manifest_matches(db)
        db.execute('UPDATE hint_scan_manifest SET rules_sha256=?', (rules_sha256(),))
        assert manifest_matches(db)


def test_runtime_hints_do_not_require_unshipped_scripts(tmp_path):
    package = tmp_path / 'site_app'
    package.mkdir()
    (package / '__init__.py').write_text('', encoding='utf-8')
    source = Path(__file__).parents[1] / 'site_app'
    for name in ('research_math_hints_l188.py', 'problem_editorial_store.py'):
        (package / name).write_bytes((source / name).read_bytes())
    code = 'import sys; sys.path.insert(0, sys.argv[1]); from site_app.research_math_hints_l188 import flags; assert flags("x_1") == (1,0,0)'
    subprocess.run([sys.executable, '-I', '-c', code, str(tmp_path)], check=True)
