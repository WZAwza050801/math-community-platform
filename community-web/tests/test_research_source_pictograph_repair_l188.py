import json
import sqlite3

import pytest

from scripts import research_source_pictograph_repair_l188 as worker
from site_app.problem_editorial_store import MARKER, digest


@pytest.fixture
def inputs(tmp_path):
    site, editorial, reviews, paper = (tmp_path / x for x in ('site.db', 'editorial.db', 'reviews.db', 'paper.tex'))
    paper.write_text(worker.PAPER_EVIDENCE['1403.7247'], encoding='utf-8')
    source = 'Let 🔍varphi and 🌀(t) be functions.'
    title = 'A question'
    body = MARKER + '\n## A question\n\nLet 🔍varphi and $🌀(t)$ be functions.'
    provenance = json.dumps({'kind': 'l188_source_exact_partial_math_v1'})
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT);')
        db.execute('INSERT INTO problems VALUES(?,?)', ('op-2026-008093', source))
        db.execute('INSERT INTO sources VALUES(?,?)', ('op-2026-008093', 'https://arxiv.org/abs/1403.7247'))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT 'today');''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)', ('op-2026-008093', 1, digest(source), digest(source), title, body, 'pending_review', 1, provenance))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('op-2026-008093', 1, digest(source), title, body, 'pending_review', provenance))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,1,?,'model','needs_revision','prior issue','{}')", ('op-2026-008093',digest(source)))
    with sqlite3.connect(reviews) as db:
        db.execute('CREATE TABLE research_reviews(uid TEXT)')
    return site, editorial, reviews, paper, source, body


def test_repairs_only_verified_symbols_and_keeps_old_history(inputs, tmp_path, monkeypatch):
    site, editorial, reviews, paper, source, body = inputs
    papers = {'1403.7247': paper}
    report = worker.preview(site, editorial, reviews, papers)
    assert len(report['items']) == 1
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    assert worker.apply(report, site, editorial, tmp_path/'metadata', reviews, papers, tmp_path/'backup')['applied'] == 1
    assert worker.apply(report, site, editorial, tmp_path/'metadata', reviews, papers, tmp_path/'backup2')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        updated, provenance = db.execute('SELECT markdown,provenance FROM editorial').fetchone()
        assert updated == body.replace('🔍varphi', 'φ').replace('🌀', 'θ')
        assert json.loads(provenance)['kind'] == worker.KIND
        assert db.execute('SELECT markdown FROM editorial_history ORDER BY revision').fetchall()[0][0] == body
        assert 'prior issue' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]
    with sqlite3.connect(site) as db:
        assert db.execute('SELECT statement FROM problems').fetchone()[0] == source


def test_rejects_new_review_changed_paper_and_unrecognised_symbol(inputs, tmp_path, monkeypatch):
    site, editorial, reviews, paper, source, body = inputs
    papers = {'1403.7247': paper}
    report = worker.preview(site, editorial, reviews, papers)
    with sqlite3.connect(reviews) as db:
        db.execute("INSERT INTO research_reviews VALUES('op-2026-008093')")
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    with pytest.raises(ValueError):
        worker.apply(report, site, editorial, tmp_path/'metadata', reviews, papers, tmp_path/'backup')
    with sqlite3.connect(reviews) as db:
        db.execute('DELETE FROM research_reviews')
    paper.write_text('altered', encoding='utf-8')
    with pytest.raises(ValueError):
        worker.apply(report, site, editorial, tmp_path/'metadata', reviews, papers, tmp_path/'backup2')
    assert worker.replace_verified('op-2026-008093', '🔍psi 🌀') == '🔍psi θ'


def test_review_added_during_backup_prevents_write(inputs, tmp_path, monkeypatch):
    site, editorial, reviews, paper, *_ = inputs
    papers = {'1403.7247': paper}
    report = worker.preview(site, editorial, reviews, papers)
    def add_review(*_):
        with sqlite3.connect(reviews) as db:
            db.execute("INSERT INTO research_reviews VALUES('op-2026-008093')")
    monkeypatch.setattr(worker, 'backup', add_review)
    with pytest.raises(ValueError, match='after backup'):
        worker.apply(report, site, editorial, tmp_path/'metadata', reviews, papers, tmp_path/'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision FROM editorial').fetchone() == (1,)
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone() == (1,)


def test_manual_history_prevents_repair(inputs):
    site, editorial, reviews, paper, source, *_ = inputs
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO editorial_history VALUES('op-2026-008093',0,?,'manual','manual','draft','{}')", (digest(source),))
    assert worker.preview(site, editorial, reviews, {'1403.7247': paper})['items'] == []


def test_repairs_source_verified_projection_composition_without_changing_other_text(inputs, tmp_path, monkeypatch):
    site, editorial, reviews, paper, *_ = inputs
    paper.write_text(r'\mathrm{vol}(P \varphi(B),\omega_0^k|_V) \geq \pi^k', encoding='utf-8')
    source = 'The estimate is vol(P*phi(B), omega_0^k|_V) >= pi^k.'
    title = 'Projection question'
    body = MARKER + '\n## ' + title + '\n\n' + r'Estimate $\mathrm{vol}(P^*\phi(B),\omega_0^k|_V)\geq\pi^k$.'
    provenance = json.dumps({'kind': 'machine_rewrite'})
    with sqlite3.connect(site) as db:
        db.execute('INSERT INTO problems VALUES(?,?)', ('op-2026-000381', source))
        db.execute('INSERT INTO sources VALUES(?,?)', ('op-2026-000381', 'https://arxiv.org/abs/1504.05258'))
    with sqlite3.connect(editorial) as db:
        row = ('op-2026-000381', 1, digest(source), title, body, 'pending_review', provenance)
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)',
                   (row[0], row[1], row[2], row[2], row[3], row[4], row[5], 1, row[6]))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', row)
    report = worker.preview(site, editorial, reviews, {'1504.05258': paper})
    assert [x['uid'] for x in report['items']] == ['op-2026-000381']
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    assert worker.apply(report, site, editorial, tmp_path/'metadata', reviews,
                        {'1504.05258': paper}, tmp_path/'backup')['applied'] == 1
    assert worker.apply(report, site, editorial, tmp_path/'metadata', reviews,
                        {'1504.05258': paper}, tmp_path/'backup2')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        new = db.execute("SELECT markdown FROM editorial WHERE uid='op-2026-000381'").fetchone()[0]
        assert new == body.replace(r'P^*\phi(B)', r'P \phi(B)')
        assert db.execute("SELECT markdown FROM editorial_history WHERE uid='op-2026-000381' AND revision=1").fetchone()[0] == body
        assert db.execute("SELECT count(*) FROM editorial_source_findings WHERE uid='op-2026-000381'").fetchone()[0] == 1


def test_projection_repair_requires_original_anchor_and_exact_paper(inputs):
    site, editorial, reviews, paper, *_ = inputs
    paper.write_text('not the quoted equation', encoding='utf-8')
    with pytest.raises(ValueError):
        worker.preview(site, editorial, reviews, {'1504.05258': paper})
