import json
import sqlite3

import pytest

from scripts import research_damaged_source_reformat_l188 as source_worker
from scripts import research_source_index_group_l188 as worker
from site_app.problem_editorial_store import MARKER,digest
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture
def ungrouped(batch,tmp_path):
    site,editorial,job,_,_=batch
    source='Suppose x_13 = 0 and y_24 is finite.'
    previous=MARKER+'\n## Machine topic\n\nA machine draft.'
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),previous))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),previous))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    with source_worker.profile_mode('needs-revision'):
        assert source_worker.create(site,editorial,job)['prepared']==1
    proposal={'math':[{'text':'x_13 = 0','context':'Suppose x_13 = 0'},
                      {'text':'y_24','context':'and y_24 is finite.'}]}
    raw=json.dumps(proposal,ensure_ascii=False)
    draft,_=source_worker.build_candidate(MARKER+'\n## Machine topic\n\n'+source,proposal)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='ready',attempts=1,breaks_json=?,candidate_sha256=?",(raw,digest(draft)))
    provenance=json.dumps({'kind':worker.SOURCE_KIND,'previous_revision':1,'proposal_hash':digest(raw),'title_origin':'machine'})
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?,revision=2,provenance=?',(draft,provenance))
        db.execute("INSERT INTO editorial_history VALUES('p1',2,?,'Machine topic',?,'pending_review',?)",(digest(source),draft,provenance))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',2,?,'model','needs_revision','Old note','{}')",(digest(source),))
    return site,editorial,job,source,draft


def test_grouping_preserves_source_history_and_notes_and_is_idempotent(ungrouped,tmp_path,monkeypatch):
    site,editorial,job,source,draft=ungrouped
    report=worker.preview(site,editorial,[job]);assert report['items'][0]['groups']==2
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        current=db.execute('SELECT markdown,revision,provenance FROM editorial').fetchone()
        assert '$x_{13} = 0$' in current[0] and '$y_{24}$' in current[0] and current[1]==3
        assert json.loads(current[2])['notation_repair']==worker.REPAIR
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=2').fetchone()[0]==draft
        assert 'Old note' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=3').fetchone()[0]
    with sqlite3.connect(site) as db:assert db.execute('SELECT statement FROM problems').fetchone()[0]==source


def test_manual_history_or_changed_receipt_is_rejected(ungrouped,tmp_path):
    site,editorial,job,source,_=ungrouped
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')


def test_failed_history_write_rolls_back(ungrouped,tmp_path,monkeypatch):
    site,editorial,job,_,draft=ungrouped
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:db.execute("CREATE TRIGGER abort_history BEFORE INSERT ON editorial_history BEGIN SELECT RAISE(ABORT,'failure'); END")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,2)


def test_only_complete_integer_subscripts_are_grouped():
    assert worker.group('x_13 + y_24')=='x_{13} + y_{24}'
    assert worker.group('x_1 + y_{24} + z_13.5')=='x_1 + y_{24} + z_13.5'
