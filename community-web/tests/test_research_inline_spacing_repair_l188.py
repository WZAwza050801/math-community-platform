import json
import sqlite3

import pytest

from scripts import research_inline_spacing_repair_l188 as worker
from site_app.problem_editorial_store import digest


@pytest.fixture
def inputs(tmp_path,monkeypatch):
    site,editorial,reviews=[tmp_path/name for name in ('site.sqlite','editorial.sqlite','reviews.sqlite')]
    source='The model N_rho = hyperbolic 3-space.'
    old=r'The model $N_\rho = $ hyperbolic $3$-space.'
    monkeypatch.setattr(worker,'UID','p1');monkeypatch.setattr(worker,'SOURCE_SHA',digest(source));monkeypatch.setattr(worker,'DRAFT_SHA',digest(old))
    provenance=json.dumps({'kind':'machine_rewrite'});sha=digest(source)
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,statement TEXT)');db.execute('INSERT INTO problems VALUES(?,?)',('p1',source))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT 'today');''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)',('p1',1,sha,sha,'title',old,'pending_review',1,provenance))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)',('p1',1,sha,'title',old,'pending_review',provenance))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'test','needs_revision','retain','{}')",(sha,))
    with sqlite3.connect(reviews) as db:db.execute('CREATE TABLE research_reviews(uid TEXT)')
    monkeypatch.setattr(worker,'backup',lambda *_:None)
    return site,editorial,reviews,old


def test_repairs_only_the_space_preserving_history_and_notes(inputs,tmp_path):
    site,editorial,reviews,old=inputs;report=worker.preview(site,editorial,reviews)
    assert worker.apply(report,site,editorial,tmp_path/'m',reviews,tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,tmp_path/'m',reviews,tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        result=db.execute('SELECT revision,markdown FROM editorial').fetchone()
        assert result==(2,old.replace(r'$N_\rho = $',r'$N_\rho =$'))
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()==(old,)
        assert 'retain' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_concurrent_human_review_or_changed_source_refuses_write(inputs,tmp_path,monkeypatch):
    site,editorial,reviews,_=inputs;report=worker.preview(site,editorial,reviews)
    def add_review(*_):
        with sqlite3.connect(reviews) as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError,match='Human review'):worker.apply(report,site,editorial,tmp_path/'m',reviews,tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT revision FROM editorial').fetchone()[0]==1
    with sqlite3.connect(reviews) as db:db.execute('DELETE FROM research_reviews')
    with sqlite3.connect(site) as db:db.execute("UPDATE problems SET statement='changed'")
    with pytest.raises(ValueError):worker.preview(site,editorial,reviews)
