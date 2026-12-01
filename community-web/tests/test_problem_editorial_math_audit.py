import sqlite3

from site_app.problem_editorial_math_audit import audit
from site_app.problem_editorial_store import digest, initialize, save_draft


def test_records_actual_renderer_failures_without_publishing(tmp_path):
    source, editorial = tmp_path / 'source.sqlite', tmp_path / 'editorial.sqlite'
    with sqlite3.connect(source) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY, statement TEXT)')
        db.execute('INSERT INTO problems VALUES (?,?)', ('op-1', 'Original.'))
    initialize(source, editorial)
    save_draft(editorial, 'op-1', digest('Original.'), 'Example',
               '<!-- problem-markdown-v1 -->\n## Example\n\n$x^2$ and $\\unknown{x}$.', 'machine', status='pending_review')
    assert audit(editorial) == 1
    assert audit(editorial) == 0
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT rendered,fallbacks,warning FROM editorial_math_audit').fetchone() == (1, 1, 1)
        assert db.execute('SELECT status FROM editorial').fetchone()[0] == 'pending_review'
