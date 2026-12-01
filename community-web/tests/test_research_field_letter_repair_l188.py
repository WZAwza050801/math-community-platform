import json
import sqlite3

import pytest

from scripts import research_field_letter_repair_l188 as worker
from site_app.problem_editorial_store import digest


@pytest.fixture
def inputs(tmp_path,monkeypatch):
    site,editorial,reviews=[tmp_path/name for name in ('site.sqlite','editorial.sqlite','reviews.sqlite')]
    source='let K denote R or C and consider a subset of C^n.'
    markdown=r'Fields $\r$ or $\c$; subset $\c^n$.'
    monkeypatch.setattr(worker,'UID','p1');monkeypatch.setattr(worker,'SOURCE_SHA',digest(source));monkeypatch.setattr(worker,'DRAFT_SHA',digest(markdown))
    provenance=json.dumps({'kind':'machine_rewrite'});sha=digest(source)
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,statement TEXT)');db.execute('INSERT INTO problems VALUES(?,?)',('p1',source))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT 'today');''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)',('p1',1,sha,sha,'title',markdown,'pending_review',1,provenance))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)',('p1',1,sha,'title',markdown,'pending_review',provenance))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'test','needs_revision','retain','{}')",(sha,))
    with sqlite3.connect(reviews) as db:db.execute('CREATE TABLE research_reviews(uid TEXT)')
    monkeypatch.setattr(worker,'backup',lambda *_:None)
    return site,editorial,reviews,source,markdown


def test_source_exact_field_repair_preserves_old_history_and_replays(inputs,tmp_path):
    site,editorial,reviews,source,old=inputs
    report=worker.preview(site,editorial,reviews)
    assert worker.apply(report,site,editorial,tmp_path/'metadata',reviews,tmp_path/'backup')['applied']==1
    assert worker.apply(report,site,editorial,tmp_path/'metadata',reviews,tmp_path/'replay')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM editorial').fetchone()==(2,'Fields $R$ or $C$; subset $C^n$.')
        assert db.execute('SELECT markdown FROM editorial_history ORDER BY revision').fetchall()==[(old,),('Fields $R$ or $C$; subset $C^n$.',)]
        assert 'retain' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_rejects_changed_source_or_human_review_before_and_after_backup(inputs,tmp_path,monkeypatch):
    site,editorial,reviews,source,old=inputs
    report=worker.preview(site,editorial,reviews)
    with sqlite3.connect(reviews) as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    with pytest.raises(ValueError,match='Human review'):worker.apply(report,site,editorial,tmp_path/'m',reviews,tmp_path/'b')
    with sqlite3.connect(reviews) as db:db.execute('DELETE FROM research_reviews')
    def add_review(*_):
        with sqlite3.connect(reviews) as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError,match='Human review'):worker.apply(report,site,editorial,tmp_path/'m',reviews,tmp_path/'race')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT revision FROM editorial').fetchone()[0]==1
    with sqlite3.connect(reviews) as db:db.execute('DELETE FROM research_reviews')
    with sqlite3.connect(site) as db:db.execute("UPDATE problems SET statement='changed'")
    with pytest.raises(ValueError):worker.preview(site,editorial,reviews)
