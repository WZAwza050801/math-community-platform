import json
import sqlite3

import pytest

from scripts import research_format_pilot_l188 as pilot
from scripts import research_source_paragraphs_l188 as worker
from site_app.problem_editorial_store import MARKER,digest
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture(autouse=True)
def review_database(tmp_path):
    with sqlite3.connect(tmp_path/'r') as db:
        db.execute('CREATE TABLE research_reviews(uid TEXT)')


@pytest.fixture
def source_draft(batch):
    site,editorial,_,_,_=batch
    first='Suppose x^2 is finite. ' + 'The hypothesis remains fixed throughout the discussion, and the data are given explicitly. '*3
    second='The original source then states the question. ' + 'The assumptions and conclusion are retained exactly as they appeared in the source. '*3
    source=first+second
    draft=MARKER+'\n## Machine topic\n\n'+source.replace('x^2','$x^2$')
    provenance=json.dumps({'kind':worker.SOURCE_KIND,'title_origin':'machine'})
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?,provenance=?',(digest(source),digest(source),draft,provenance))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?,provenance=?',(digest(source),draft,provenance))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    return site,editorial,source,draft


def make_ready(source_draft,tmp_path):
    site,editorial,source,draft=source_draft
    sample=tmp_path/'sample.json';job=tmp_path/'job.db'
    assert worker.create(site,editorial,sample,job)['prepared']==1
    proposal={'break_before':['The original source then states the question.']}
    candidate=pilot.build_candidate(draft,proposal)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(candidate)))
    return job,candidate


def test_sentence_break_preserves_math_source_history_review_and_replay(source_draft,tmp_path,monkeypatch):
    site,editorial,source,draft=source_draft;job,candidate=make_ready(source_draft,tmp_path)
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    report=worker.preview(site,editorial,[job]);assert report['items'][0]['breaks']==1
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        current=db.execute('SELECT markdown,revision,provenance FROM editorial').fetchone()
        assert current[0]==candidate and current[1]==2 and current[0].replace('\n\nThe original',' The original')==draft
        assert json.loads(current[2])['title_origin']=='machine'
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]
    assert '$x^2$' in current[0]


def test_manual_history_or_changed_source_blocks_application(source_draft,tmp_path):
    site,editorial,source,_=source_draft;job,_=make_ready(source_draft,tmp_path)
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')


def test_human_review_excluded_at_create_preview_and_apply(source_draft,tmp_path,monkeypatch):
    site,editorial,_,draft=source_draft;job,_=make_ready(source_draft,tmp_path)
    report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert worker.create(site,editorial,tmp_path/'skip.json',tmp_path/'skip.db',reviews=tmp_path/'r')['prepared']==0
    assert not worker.preview(site,editorial,[job],reviews=tmp_path/'r')['items']
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(tmp_path/'r') as db:db.execute('DELETE FROM research_reviews')
    def add_review(*args):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)


def test_review_store_required_for_writes_and_replay_preserves_later_review(source_draft,tmp_path,monkeypatch):
    site,editorial,_,_=source_draft;job,_=make_ready(source_draft,tmp_path)
    report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(FileNotFoundError):
        worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'missing',tmp_path/'b')
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(tmp_path/'r') as db:assert db.execute('SELECT count(*) FROM research_reviews').fetchone()==(1,)


def test_failed_history_write_rolls_back_current(source_draft,tmp_path,monkeypatch):
    site,editorial,_,draft=source_draft;job,_=make_ready(source_draft,tmp_path)
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:db.execute("CREATE TRIGGER abort_history BEFORE INSERT ON editorial_history BEGIN SELECT RAISE(ABORT,'failure'); END")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)


def test_previous_attempt_is_skipped_for_same_input(source_draft,tmp_path):
    site,editorial,_,_=source_draft;job,_=make_ready(source_draft,tmp_path)
    assert worker.create(site,editorial,tmp_path/'next.json',tmp_path/'next.db',exclude_jobs=(job,))['prepared']==0


def test_old_renderer_receipt_still_excludes_an_attempt_but_cannot_be_applied(source_draft,tmp_path):
    site,editorial,_,_=source_draft;job,_=make_ready(source_draft,tmp_path)
    with sqlite3.connect(job) as db:db.execute("UPDATE renderer_manifest SET sha256=?",('a'*64,))
    assert worker.create(site,editorial,tmp_path/'old.json',tmp_path/'old.db',exclude_source_jobs=(job,))['prepared']==0
    with pytest.raises(ValueError,match='renderer'):
        worker.preview(site,editorial,[job])
    with sqlite3.connect(job) as db:db.execute("UPDATE renderer_manifest SET sha256='invalid'")
    with pytest.raises(ValueError,match='Excluded'):
        worker.create(site,editorial,tmp_path/'invalid.json',tmp_path/'invalid.db',exclude_source_jobs=(job,))


def test_source_exclusion_skips_already_attempted_text_after_format_only_revision(source_draft,tmp_path):
    site,editorial,source,draft=source_draft;job,_=make_ready(source_draft,tmp_path)
    with sqlite3.connect(editorial) as db:
        old=db.execute('SELECT title,markdown,status,provenance FROM editorial WHERE uid=?',('p1',)).fetchone()
        db.execute('UPDATE editorial SET revision=2 WHERE uid=?',('p1',))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)',('p1',2,digest(source),*old))
    assert worker.create(site,editorial,tmp_path/'exact.json',tmp_path/'exact.db',exclude_jobs=(job,))['prepared']==1
    assert worker.create(site,editorial,tmp_path/'source.json',tmp_path/'source.db',exclude_source_jobs=(job,))['prepared']==0


def test_baseline_paragraphs_keep_distinct_waiting_for_math_label(source_draft,tmp_path,monkeypatch):
    site,editorial,_,draft=source_draft
    provenance=json.dumps({'kind':worker.BASE_KIND,'title_origin':'machine'})
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET provenance=?',(provenance,))
        db.execute('UPDATE editorial_history SET provenance=?',(provenance,))
    job=tmp_path/'base.db';sample=tmp_path/'base.json'
    assert worker.create(site,editorial,sample,job,only_baseline=True)['prepared']==1
    proposal={'break_before':['The original source then states the question.']};candidate=pilot.build_candidate(draft,proposal)
    with sqlite3.connect(job) as db:db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(candidate)))
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    report=worker.preview(site,editorial,[job])
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    with sqlite3.connect(editorial) as db:
        current=db.execute('SELECT provenance,markdown FROM editorial').fetchone()
        assert json.loads(current[0])['kind']==worker.BASE_PARAGRAPH_KIND and current[1]==candidate
