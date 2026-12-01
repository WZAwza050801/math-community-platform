import pytest
import sqlite3

from site_app.problem_editorial_rewrite import validate_proposal, run
from site_app.problem_editorial_store import initialize


def test_draft_requires_matching_title_supported_format_and_preserves_numbers():
    source = 'For n >= 2, does the claim hold for q = 3?'
    valid = {'title': 'A question', 'markdown': '<!-- problem-markdown-v1 -->\n## A question\n\nFor $n\\ge 2$, is $q=3$ allowed?'}
    assert validate_proposal(source, valid) == valid
    with pytest.raises(ValueError):
        validate_proposal(source, {**valid, 'markdown': valid['markdown'].replace('q=3', 'q=4')})
    with pytest.raises(ValueError):
        validate_proposal(source, {**valid, 'title': 'Another title'})
    with pytest.raises(ValueError):
        validate_proposal(source, {**valid, 'markdown': valid['markdown'] + '\n#### Unsupported'})


def test_failed_draft_can_be_retried_once_with_another_model(tmp_path, monkeypatch):
    source, editorial = tmp_path / 'source.sqlite', tmp_path / 'editorial.sqlite'
    with sqlite3.connect(source) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY,statement TEXT)')
        db.execute('INSERT INTO problems VALUES (?,?)', ('op-1', 'Is $x=1$?'))
    initialize(source, editorial)
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET status='needs_revision', provenance='first model'")
    for key, value in {'EDITORIAL_API_BASE': 'https://example.org', 'EDITORIAL_API_KEY': 'test',
                       'EDITORIAL_MODEL': 'second model'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr('site_app.problem_editorial_rewrite.call_model', lambda *args: (
        {'title': 'Question', 'markdown': '<!-- problem-markdown-v1 -->\n## Question\n\nIs $x=1$?'},
        {'prompt_tokens': 10, 'completion_tokens': 3}))
    assert run(source, editorial, 5, 1, False, retry_failed=True)['pending_review'] == 1
    assert run(source, editorial, 5, 1, False, retry_failed=True)['attempted'] == 0
