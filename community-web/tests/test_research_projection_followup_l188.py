import json
import sqlite3

import pytest

from scripts import research_projection_followup_l188 as followup
from scripts import research_source_pictograph_repair_l188 as worker
from site_app.problem_editorial_store import MARKER, digest


@pytest.fixture
def data(tmp_path):
    site, editorial, reviews, paper = (tmp_path / x for x in ('site.db', 'editorial.db', 'reviews.db', 'paper.tex'))
    paper.write_text(followup.PAPER_EVIDENCE, encoding='utf-8')
    source = 'The first formula is vol(P*phi(B), omega_0). The corollary is vol(P*phi(z+rB), omega_0).'
    title = 'Projection question'
    previous = MARKER + '\n## ' + title + '\n\n' + r'$P^*\phi(B)$ and $P^*\phi(z + rB)$.'
    current = previous.replace(r'P^*\phi(B)', r'P \phi(B)')
    first_prov = json.dumps({'kind': 'machine_rewrite'})
    second_prov = json.dumps({'kind': worker.KIND, 'previous_revision': 1})
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT);')
        db.execute('INSERT INTO problems VALUES(?,?)', ('op-2026-003919', source))
        db.execute('INSERT INTO sources VALUES(?,?)', ('op-2026-003919', 'https://arxiv.org/abs/1504.05258'))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT 'today');''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)', ('op-2026-003919', 2, digest(source), digest(source), title, current, 'pending_review', 1, second_prov))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('op-2026-003919', 1, digest(source), title, previous, 'pending_review', first_prov))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('op-2026-003919', 2, digest(source), title, current, 'pending_review', second_prov))
    with sqlite3.connect(reviews) as db:
        db.execute('CREATE TABLE research_reviews(uid TEXT)')
    return site, editorial, reviews, paper, current


def test_followup_corrects_only_second_formula_and_is_idempotent(data, tmp_path, monkeypatch):
    site, editorial, reviews, paper, current = data
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    with followup.profile():
        report = worker.preview(site, editorial, reviews, {'1504.05258': paper})
        assert len(report['items']) == 1
        assert worker.apply(report, site, editorial, tmp_path/'metadata', reviews, {'1504.05258': paper}, tmp_path/'b')['applied'] == 1
        assert worker.apply(report, site, editorial, tmp_path/'metadata', reviews, {'1504.05258': paper}, tmp_path/'b2')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        updated = db.execute('SELECT markdown FROM editorial').fetchone()[0]
        assert updated == current.replace(r'P^*\phi(z + rB)', r'P \phi(z + rB)')
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone()[0] == 3


def test_followup_rejects_human_review_and_changed_paper(data):
    site, editorial, reviews, paper, _ = data
    with sqlite3.connect(reviews) as db:
        db.execute("INSERT INTO research_reviews VALUES('op-2026-003919')")
    with followup.profile():
        assert not worker.preview(site, editorial, reviews, {'1504.05258': paper})['items']
        paper.write_text('different paper', encoding='utf8')
        with pytest.raises(ValueError):
            worker.preview(site, editorial, reviews, {'1504.05258': paper})
