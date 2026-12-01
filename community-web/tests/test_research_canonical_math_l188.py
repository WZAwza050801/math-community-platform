import json
import sqlite3

import pytest

from scripts.research_canonical_math_pilot_l188 import build_candidate
from scripts import research_canonical_math_apply_l188 as importer
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256


def draft(body):
    return '<!-- problem-markdown-v1 -->\n## A title\n\n' + body


def mark(expression, context):
    return {'math': [{'text': expression, 'context': context}]}


def test_adds_delimiters_without_changing_existing_characters():
    text = draft('Suppose x^2 is finite and $y$ is fixed.')
    candidate, added = build_candidate(text, mark('x^2', 'Suppose x^2 is finite'))
    assert candidate == draft('Suppose $x^2$ is finite and $y$ is fixed.')
    assert added == ['x^2']


@pytest.mark.parametrize('body,expression,context', [
    ('Suppose x^2 + y^2 = 1.', 'x^2', 'Suppose x^2 + y^2'),
    ('Suppose x^2 + y^2 = 1.', 'y^2', 'x^2 + y^2 = 1'),
    ('Already $x^2$ is fixed.', 'x^2', 'Already $x^2$ is fixed'),
    ('See `x^2` for code.', 'x^2', 'See `x^2` for code'),
    ('## x^2 is a heading\n\nText.', 'x^2', '## x^2 is a heading'),
    ('The value x^2 is given twice: x^2.', 'x^2', 'x^2'),
])
def test_rejects_partial_ambiguous_or_non_prose_math(body, expression, context):
    with pytest.raises(ValueError):
        build_candidate(draft(body), mark(expression, context))


def test_rejects_formula_rewriting():
    with pytest.raises(ValueError):
        build_candidate(draft('Suppose x^2 is finite.'), mark(r'x^{2}', 'Suppose x^2 is finite.'))


@pytest.mark.parametrize('kind', ['machine_rewrite', 'machine_draft'])
def test_apply_keeps_source_history_and_review_and_is_repeatable(tmp_path, monkeypatch, kind):
    site, editorial, job = (tmp_path / name for name in ('site.db', 'draft.db', 'job.db'))
    source = 'Original source.'
    old = draft('Suppose x^2 is finite and $y$ is fixed.')
    new = draft('Suppose $x^2$ is finite and $y$ is fixed.')
    provenance = json.dumps({'kind': kind})
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,statement TEXT)')
        db.execute('INSERT INTO problems VALUES(?,?)', ('p1', source))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT,revision INTEGER,in_source INTEGER);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP);''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)', ('p1', digest(source), digest(source), 'Example', old, 'pending_review', provenance, 1, 1))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('p1', 1, digest(source), 'Example', old, 'pending_review', provenance))
        db.execute('INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,?,?,?)', ('p1', 1, digest(source), 'model', 'needs_revision', 'question', '{}'))
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE manifest(model TEXT,prompt_version TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?)', (importer.MODEL, importer.VERSION))
        db.execute('CREATE TABLE renderer_manifest(sha256 TEXT)')
        db.execute('INSERT INTO renderer_manifest VALUES(?)', (renderer_sha256(),))
        db.execute('CREATE TABLE tasks(kind TEXT,uid TEXT,source_hash TEXT,revision INTEGER,draft_sha256 TEXT,breaks_json TEXT,candidate_sha256 TEXT,input_tokens INTEGER,output_tokens INTEGER,state TEXT)')
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?)', ('canonical', 'p1', digest(source), 1, digest(old), json.dumps(mark('x^2', 'Suppose x^2 is finite')), digest(new), 10, 2, 'ready'))
    backups = []
    monkeypatch.setattr(importer, 'backup', lambda *args: backups.append(args))
    report = importer.preview(site, editorial, [job])
    assert importer.apply(report, site, editorial, [job], tmp_path/'meta', tmp_path/'review', tmp_path/'backup')['applied'] == 1
    assert importer.apply(report, site, editorial, [job], tmp_path/'meta', tmp_path/'review', tmp_path/'backup')['already_applied'] == 1
    assert len(backups) == 1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM editorial_history ORDER BY revision').fetchall() == [(1, old), (2, new)]
        assert db.execute("SELECT count(*) FROM editorial_machine_review WHERE revision=2 AND verdict='needs_revision'").fetchone()[0] == 1
    with sqlite3.connect(site) as db:
        db.execute('UPDATE problems SET statement=?', ('changed',))
    with pytest.raises(ValueError):
        importer.apply(report, site, editorial, [job], tmp_path/'meta', tmp_path/'review', tmp_path/'other')
