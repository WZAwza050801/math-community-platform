import json
import sqlite3

import pytest

from scripts import research_title_simple_math_l188 as worker
from site_app.problem_editorial_store import MARKER, digest
from site_app.research_aux_math_l188 import renderer_sha256


@pytest.fixture
def batch(tmp_path):
    site, editorial, audit, reviews = (tmp_path / name for name in ('site.db', 'editorial.db', 'audit.db', 'reviews.db'))
    source = 'For R^2 consider x^2 and a fixed constant.'
    title = 'An estimate on R^2'
    draft = MARKER + '\n## ' + title + '\n\nThe original formula is $x^2$.'
    provenance = json.dumps({'kind': 'machine_rewrite', 'model': 'example'})
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY,statement TEXT)')
        db.execute('INSERT INTO problems VALUES(?,?)', ('p1', source))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,
            title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,
                reviewed_at TEXT DEFAULT '2026-11-30');''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)', ('p1', 1, digest(source), digest(source), title, draft, 'pending_review', 1, provenance))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('p1', 1, digest(source), title, draft, 'pending_review', provenance))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'model','needs_revision','Check source.','{}')", (digest(source),))
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)', (worker.SCAN_FORMAT, renderer_sha256()))
        db.execute('CREATE TABLE body_math_scan(uid TEXT,revision INTEGER,source_hash TEXT,draft_sha256 TEXT,fallbacks INTEGER,warning INTEGER)')
        db.execute('INSERT INTO body_math_scan VALUES(?,?,?,?,0,0)', ('p1', 1, digest(source), digest(draft)))
    with sqlite3.connect(reviews) as db:
        db.execute('CREATE TABLE research_reviews(uid TEXT, draft_revision INTEGER)')
    return site, editorial, audit, reviews, source, title, draft


def test_title_preview_accepts_verified_newline_repair_history(batch):
    site, editorial, audit, reviews, source, title, draft = batch
    provenance = json.dumps({'kind': 'l188_machine_newline_escape_repair'})
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET provenance=? WHERE uid='p1'", (provenance,))
        db.execute("UPDATE editorial_history SET provenance=? WHERE uid='p1'", (provenance,))
    assert len(worker.preview(site, editorial, audit, reviews)['items']) == 1


def test_source_backed_title_math_preserves_body_history_and_review(batch, tmp_path, monkeypatch):
    site, editorial, audit, reviews, source, title, draft = batch
    report = worker.preview(site, editorial, audit, reviews)
    assert len(report['items']) == 1 and report['items'][0]['expressions'] == 1
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    assert worker.apply(report, site, editorial, audit, tmp_path/'metadata', reviews, tmp_path/'before')['applied'] == 1
    assert worker.apply(report, site, editorial, audit, tmp_path/'metadata', reviews, tmp_path/'replay')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        new_title, new_draft, provenance = db.execute('SELECT title,markdown,provenance FROM editorial').fetchone()
        assert new_title == 'An estimate on $R^2$'
        assert new_draft.split('\n\n', 1)[1] == draft.split('\n\n', 1)[1]
        assert json.loads(provenance)['kind'] == 'machine_rewrite'
        assert db.execute('SELECT title FROM editorial_history ORDER BY revision').fetchall() == [(title,), (new_title,)]
        assert 'Check source.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]
    with sqlite3.connect(site) as db:
        assert db.execute('SELECT statement FROM problems').fetchone()[0] == source


def test_unverified_or_ambiguous_title_notation_is_not_added(batch):
    site, editorial, audit, reviews, source, title, draft = batch
    with sqlite3.connect(site) as db:
        db.execute('UPDATE problems SET statement=?', ('For S^2, consider x^2.',))
    assert worker.preview(site, editorial, audit, reviews)['items'] == []
    assert worker.delimit_title('An estimate on R^2', 'For S^2, consider x^2.') == ('An estimate on R^2', [])
    assert worker.delimit_title('An operator A_2(B_3)', 'A_2(B_3)') == ('An operator A_2(B_3)', [])
    assert worker.delimit_title('An estimate on $R^2$', 'For R^2.') == ('An estimate on $R^2$', [])
    assert worker.delimit_title('An estimate on R^2', 'See https://example.org/R^2') == ('An estimate on R^2', [])


def test_manual_history_and_any_human_review_are_not_overwritten(batch, tmp_path, monkeypatch):
    site, editorial, audit, reviews, source, title, draft = batch
    report = worker.preview(site, editorial, audit, reviews)
    with sqlite3.connect(reviews) as db:
        db.execute("INSERT INTO research_reviews VALUES('p1',1)")
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    with pytest.raises(ValueError):
        worker.apply(report, site, editorial, audit, tmp_path/'metadata', reviews, tmp_path/'before')
    with sqlite3.connect(reviews) as db:
        db.execute('DELETE FROM research_reviews')
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')", (digest(source),))
    assert worker.preview(site, editorial, audit, reviews)['items'] == []


def test_scan_renderer_or_draft_changes_are_detected(batch):
    site, editorial, audit, reviews, *_ = batch
    with sqlite3.connect(audit) as db:
        db.execute("UPDATE scan_manifest SET renderer_sha256=?", ('0'*64,))
    with pytest.raises(ValueError, match='renderer'):
        worker.preview(site, editorial, audit, reviews)


def test_review_added_after_preview_prevents_all_writes(batch, tmp_path, monkeypatch):
    site, editorial, audit, reviews, *_ = batch
    report = worker.preview(site, editorial, audit, reviews)
    def add_review(*_):
        with sqlite3.connect(reviews) as db:
            db.execute("INSERT INTO research_reviews VALUES('p1',1)")
    monkeypatch.setattr(worker, 'backup', add_review)
    with pytest.raises(ValueError, match='Inputs changed'):
        worker.apply(report, site, editorial, audit, tmp_path/'metadata', reviews, tmp_path/'before')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision FROM editorial').fetchone() == (1,)
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone() == (1,)
