import json
import sqlite3

import pytest

from scripts import research_damaged_source_reformat_l188 as worker
from site_app.problem_editorial_store import MARKER,digest
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture
def machine(batch,tmp_path):
    site,editorial,job,source,_=batch
    draft=MARKER+'\n## Machine topic\n\nSuppose x^2 is finite. Does y_1 equal 2?\n\nExisting machine wording remains.'
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?',(draft,))
        db.execute('UPDATE editorial_history SET markdown=?',(draft,))
    with sqlite3.connect(tmp_path/'r') as db:db.execute('CREATE TABLE research_reviews(uid TEXT)')
    return site,editorial,job,source,draft


def test_machine_followup_only_adds_source_matched_math(machine,tmp_path,monkeypatch):
    site,editorial,job,source,draft=machine
    with worker.profile_mode('machine-followup'):
        assert worker.create(site,editorial,job,reviews=tmp_path/'r')['prepared']==1
        proposal={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
        revised,_=worker.build_candidate(draft,proposal)
        with sqlite3.connect(job) as db:db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(revised)))
        report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
        assert len(report['items'])==1 and report['items'][0]['expressions']==1
        monkeypatch.setattr(worker,'backup',lambda *args:None)
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        text,provenance,revision=db.execute('SELECT markdown,provenance,revision FROM editorial').fetchone()
        assert text==revised and text.replace('$','')==draft and revision==2
        assert json.loads(provenance)['kind']=='machine_rewrite'
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_machine_followup_rejects_human_or_unmatched_source(machine,tmp_path,monkeypatch):
    site,editorial,job,_,draft=machine
    with worker.profile_mode('machine-followup'):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
        assert worker.create(site,editorial,job,reviews=tmp_path/'r')['prepared']==0
        with sqlite3.connect(tmp_path/'r') as db:db.execute('DELETE FROM research_reviews')
        assert worker.create(site,editorial,tmp_path/'new.db',reviews=tmp_path/'r')['prepared']==1
        assert not worker.source_proposal('No matching source.',draft,{'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]})['math']
        with sqlite3.connect(editorial) as db:db.execute("INSERT INTO editorial_history VALUES('p1',0,'hash','Manual','Manual','draft','{}')")
        assert worker.create(site,editorial,tmp_path/'manual.db',reviews=tmp_path/'r')['prepared']==0


def test_machine_followup_review_after_backup_blocks_write(machine,tmp_path,monkeypatch):
    site,editorial,job,_,draft=machine
    with worker.profile_mode('machine-followup'):
        worker.create(site,editorial,job,reviews=tmp_path/'r')
        proposal={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
        revised,_=worker.build_candidate(draft,proposal)
        with sqlite3.connect(job) as db:db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(revised)))
        report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
        def add_review(*args):
            with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
        monkeypatch.setattr(worker,'backup',add_review)
        with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)
