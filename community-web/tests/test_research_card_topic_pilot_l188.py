import pytest
import sqlite3

from scripts.research_card_topic_pilot_l188 import candidate, retry_uncertain, PROMPT, base
from site_app.problem_editorial_store import MARKER
from site_app.research_aux_math_l188 import renderer_sha256


def test_topic_title_preserves_source_and_requires_grounding():
    source = 'The paper asks about stable commutator length in a free group. Formula: $x^2+y^2=z^2$.'
    title, markdown = candidate(source, {'title': 'Stable commutator length in free groups'})
    assert title == 'Stable commutator length in free groups'
    assert markdown == MARKER + '\n## ' + title + '\n\n' + source
    assert candidate(source, {'title': ''}) == ('', '')
    with pytest.raises(ValueError):
        candidate(source, {'title': 'The Riemann hypothesis and prime numbers'})
    with pytest.raises(ValueError):
        candidate(source, {'title': 'Stable commutator length is always integer'})
    with pytest.raises(ValueError):
        candidate(source, {'title': 'Stable commutator length in $F_2$'})
    with pytest.raises(ValueError):
        candidate(source, {'title': 'Stable commutator length in 17 free groups'})


def test_topic_candidate_refuses_unexpected_shape_and_markup():
    source = 'The source concerns geometric flows on closed manifolds.'
    for value in ({'title': 'Geometric flows on closed manifolds', 'extra': True},
                  {'title': 42}, {'title': 'Geometric flows\non closed manifolds'},
                  {'title': '<script>geometric flows</script>'}):
        with pytest.raises(ValueError):
            candidate(source, value)


def test_retry_only_resets_uncertain_and_refuses_inflight(tmp_path):
    job = tmp_path/'job.sqlite'
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE tasks(uid TEXT,state TEXT)')
        db.execute('CREATE TABLE manifest(model TEXT,prompt TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (base.MODEL, PROMPT, renderer_sha256()))
        db.executemany('INSERT INTO tasks VALUES(?,?)',[('a','uncertain'),('b','ready'),('c','inflight')])
    with pytest.raises(ValueError):
        retry_uncertain(job)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='invalid' WHERE uid='c'")
    assert retry_uncertain(job) == 1
    with sqlite3.connect(job) as db:
        assert db.execute('SELECT uid,state FROM tasks ORDER BY uid').fetchall() == [('a','pending'),('b','ready'),('c','invalid')]
