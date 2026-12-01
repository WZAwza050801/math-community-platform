import sqlite3

from site_app.problem_editorial_review import audit
from site_app.problem_editorial_store import digest, get_article, initialize, save_draft


def test_machine_assessment_is_recorded_without_publishing(tmp_path, monkeypatch):
    source, editorial = tmp_path / 'source.sqlite', tmp_path / 'editorial.sqlite'
    with sqlite3.connect(source) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY, statement TEXT)')
        db.execute('INSERT INTO problems VALUES (?,?)', ('op-1', 'Is $x=1$?'))
    initialize(source, editorial)
    save_draft(editorial, 'op-1', digest('Is $x=1$?'), 'Question',
               '<!-- problem-markdown-v1 -->\n## Question\n\nIs $x=1$?', 'machine', status='pending_review')
    for key, value in {'EDITORIAL_API_BASE': 'https://example.org', 'EDITORIAL_API_KEY': 'test',
                       'EDITORIAL_MODEL': 'mock'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr('site_app.problem_editorial_review.review_one',
                        lambda *args: ({'verdict': 'pass', 'notes': 'Machine assessment.'},
                                       {'prompt_tokens': 10, 'completion_tokens': 2}))
    result = audit(source, editorial, 10, False)
    assert result['pass'] == 1 and result['input_tokens'] == 10
    assert get_article(editorial, 'op-1', 'Is $x=1$?') is None
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT verdict FROM editorial_machine_review').fetchone()[0] == 'pass'
