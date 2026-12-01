import json
import sqlite3

import pytest

from scripts import research_review_source_baseline_l188 as worker
from site_app.problem_editorial_store import MARKER,digest
from site_app.research_aux_math_l188 import renderer_sha256
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture(autouse=True)
def review_database(tmp_path):
    with sqlite3.connect(tmp_path/'r') as db:db.execute('CREATE TABLE research_reviews(uid TEXT)')


@pytest.fixture
def baseline(batch,tmp_path):
    site,editorial,_,_,_=batch
    source='The source states that $x^2$ holds under the given assumptions.'
    draft=MARKER+'\n## Machine topic\n\nA machine rewrite that needs checking.'
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),draft))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),draft))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    audit=tmp_path/'audit.db'
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(worker.SCAN_FORMAT,renderer_sha256()))
        db.execute('CREATE TABLE body_math_scan(uid TEXT,revision INTEGER,source_hash TEXT,draft_sha256 TEXT)')
        db.execute('INSERT INTO body_math_scan VALUES(?,?,?,?)',('p1',1,digest(source),digest(draft)))
    return site,editorial,audit,source,draft


def test_source_baseline_preserves_old_draft_review_and_replay(baseline,tmp_path,monkeypatch):
    site,editorial,audit,source,draft=baseline
    report=worker.preview(site,editorial,audit);assert len(report['items'])==1 and report['items'][0]['rendered']==1
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        current=db.execute('SELECT markdown,revision,provenance FROM editorial').fetchone()
        assert current[0]==MARKER+'\n## Machine topic\n\n'+source and current[1]==2
        assert json.loads(current[2])['kind']==worker.KIND and json.loads(current[2])['title_origin']=='machine'
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_undelimited_math_or_manual_history_is_not_silently_overwritten(baseline,tmp_path):
    site,editorial,audit,source,_=baseline
    report=worker.preview(site,editorial,audit)
    with sqlite3.connect(editorial) as db:db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
    with pytest.raises(ValueError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')
    source='The source states that x^2 holds.'
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute("DELETE FROM editorial_history WHERE revision=0")
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?',(digest(source),digest(source)))
        db.execute('UPDATE editorial_history SET source_hash=?',(digest(source),))
    with sqlite3.connect(audit) as db:db.execute('UPDATE body_math_scan SET source_hash=?',(digest(source),))
    assert worker.preview(site,editorial,audit)['items']==[]


def test_human_review_blocks_baseline_before_and_after_backup(baseline,tmp_path,monkeypatch):
    site,editorial,audit,_,draft=baseline
    report=worker.preview(site,editorial,audit,reviews=tmp_path/'r')
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert not worker.preview(site,editorial,audit,reviews=tmp_path/'r')['items']
    with pytest.raises(ValueError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(tmp_path/'r') as db:db.execute('DELETE FROM research_reviews')
    def add_review(*args):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)


def test_baseline_replay_after_review_and_missing_review_database(baseline,tmp_path,monkeypatch):
    site,editorial,audit,_,_=baseline
    report=worker.preview(site,editorial,audit,reviews=tmp_path/'r')
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(FileNotFoundError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'missing',tmp_path/'b')
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1


def test_failed_history_write_rolls_back(baseline,tmp_path,monkeypatch):
    site,editorial,audit,_,draft=baseline;report=worker.preview(site,editorial,audit)
    with sqlite3.connect(editorial) as db:db.execute("CREATE TRIGGER abort_history BEFORE INSERT ON editorial_history BEGIN SELECT RAISE(ABORT,'failure'); END")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)
