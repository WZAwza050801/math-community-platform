import sqlite3

import pytest

from scripts import research_source_simple_math_l188 as worker
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256
from test_research_machine_followup_math_l188 import machine
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture
def scan(machine,tmp_path):
    site,editorial,_,source,draft=machine
    audit=tmp_path/'audit.db'
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(worker.SCAN_FORMAT,renderer_sha256()))
        db.execute('CREATE TABLE body_math_scan(uid TEXT,revision INTEGER,source_hash TEXT,draft_sha256 TEXT,fallbacks INTEGER,warning INTEGER)')
        db.execute('INSERT INTO body_math_scan VALUES(?,?,?,?,0,0)',('p1',1,digest(source),digest(draft)))
    return audit


def test_machine_simple_preserves_draft_history_and_notes(machine,scan,tmp_path,monkeypatch):
    site,editorial,_,source,draft=machine
    report=worker.preview(site,editorial,scan,reviews=tmp_path/'r',profile='machine-simple')
    assert len(report['items'])==1 and report['items'][0]['expressions']==2
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,scan,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,scan,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        new,revision=db.execute('SELECT markdown,revision FROM editorial').fetchone()
        assert new.replace('$','')==draft and '$x^2$' in new and '$y_1$' in new and revision==2
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_machine_simple_requires_complete_source_tokens_and_no_reviews(machine,scan,tmp_path):
    site,editorial,_,source,draft=machine
    changed=source.replace('x^2','x^20')
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(changed,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?',(digest(changed),digest(changed)))
        db.execute('UPDATE editorial_history SET source_hash=?',(digest(changed),))
    with sqlite3.connect(scan) as db:db.execute('UPDATE body_math_scan SET source_hash=?',(digest(changed),))
    assert worker.preview(site,editorial,scan,reviews=tmp_path/'r',profile='machine-simple')['items']==[]
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?',(digest(source),digest(source)))
        db.execute('UPDATE editorial_history SET source_hash=?',(digest(source),))
    with sqlite3.connect(scan) as db:db.execute('UPDATE body_math_scan SET source_hash=?',(digest(source),))
    assert worker.preview(site,editorial,scan,reviews=tmp_path/'r',profile='machine-simple')['items']==[]


def test_machine_simple_late_review_aborts_write(machine,scan,tmp_path,monkeypatch):
    site,editorial,_,_,draft=machine
    report=worker.preview(site,editorial,scan,reviews=tmp_path/'r',profile='machine-simple')
    def add_review(*args):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError):worker.apply(report,site,editorial,scan,tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)
