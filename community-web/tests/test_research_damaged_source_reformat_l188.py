import json
import sqlite3

import pytest

from scripts import research_damaged_source_reformat_l188 as worker
from site_app.problem_editorial_store import MARKER, digest
from site_app.research_aux_math_l188 import renderer_sha256


@pytest.fixture(autouse=True)
def review_database(tmp_path):
    with sqlite3.connect(tmp_path/'r') as db:db.execute('CREATE TABLE research_reviews(uid TEXT)')


@pytest.fixture
def batch(tmp_path):
    site,editorial,job=(tmp_path/name for name in ('site.db','editorial.db','job.db'))
    source='Suppose x^2 is finite. Does y_1 equal 2?'
    old=MARKER+'\n## Machine topic\n\nA damaged $\\foo\x08ar{z}$.'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,title TEXT,statement TEXT)')
        db.execute('INSERT INTO problems VALUES(?,?,?)',('p1','Source paper title',source))
        db.execute('CREATE TABLE research_meta(uid TEXT,rep_label TEXT,rep_paper_status TEXT)')
        db.execute('INSERT INTO research_meta VALUES(?,?,?)',('p1','question','unknown'))
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TABLE editorial(uid TEXT,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,
                    status TEXT,provenance TEXT,revision INTEGER,in_source INTEGER)''')
        db.execute('''CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,
                    markdown TEXT,status TEXT,provenance TEXT)''')
        db.execute('''CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER)''')
        db.execute('''CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,
                    verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT '2026-11-30')''')
        provenance=json.dumps({'kind':'machine_rewrite'})
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)',('p1',digest(source),digest(source),'Machine topic',old,'pending_review',provenance,1,1))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)',('p1',1,digest(source),'Machine topic',old,'pending_review',provenance))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'model','needs_revision','Check original.','{}')",(digest(source),))
    return site,editorial,job,source,old


def ready(job,source):
    base=MARKER+'\n## Machine topic\n\n'+source
    proposal={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
    revised,_=worker.build_candidate(base,proposal)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,input_tokens=10,output_tokens=2,attempts=1",
                   (json.dumps(proposal),digest(revised)))


def test_new_draft_is_built_from_source_and_preserves_history_and_review(batch,tmp_path,monkeypatch):
    site,editorial,job,source,old=batch
    assert worker.create(site,editorial,job)['prepared']==1
    ready(job,source)
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    report=worker.preview(site,editorial,[job]);assert len(report['items'])==1
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        current=db.execute('SELECT markdown,status,provenance,revision FROM editorial').fetchone()
        history=db.execute('SELECT markdown FROM editorial_history ORDER BY revision').fetchall()
        inherited=db.execute("SELECT notes FROM editorial_machine_review WHERE revision=2").fetchone()[0]
    assert current[0].split('\n\n',1)[1].replace('$','')==source
    assert '$x^2$' in current[0] and current[1]=='pending_review' and current[3]==2
    assert json.loads(current[2])['kind']==worker.KIND and history[0][0]==old
    assert 'Check original.' in inherited


def test_source_or_manual_history_change_is_never_overwritten(batch,tmp_path):
    site,editorial,job,source,old=batch
    worker.create(site,editorial,job);ready(job,source)
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')


def test_human_review_blocks_reformat_before_and_after_backup(batch,tmp_path,monkeypatch):
    site,editorial,job,source,old=batch
    worker.create(site,editorial,job);ready(job,source)
    report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert worker.create(site,editorial,tmp_path/'skipped.db',reviews=tmp_path/'r')['prepared']==0
    assert not worker.preview(site,editorial,[job],reviews=tmp_path/'r')['items']
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(tmp_path/'r') as db:db.execute('DELETE FROM research_reviews')
    def add_review(*args):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(old,1)


def test_reformat_replay_after_human_review_never_rewrites(batch,tmp_path,monkeypatch):
    site,editorial,job,source,_=batch
    worker.create(site,editorial,job);ready(job,source)
    report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(FileNotFoundError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'missing',tmp_path/'b')
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1


def test_generated_formula_must_be_source_exact(batch):
    _,_,_,source,_=batch
    base=MARKER+'\n## Machine topic\n\n'+source
    assert worker.source_proposal(source,base,{'math':[{'text':'z^2','context':'Suppose z^2 is finite.'}]})=={'math':[]}
    assert worker.source_proposal(source,base,{'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]})['math']


def test_model_receipt_is_not_repeated_and_changed_source_is_rejected(batch,monkeypatch):
    site,editorial,job,source,old=batch
    worker.create(site,editorial,job)
    monkeypatch.setenv('DEEPSEEK_API_KEY','fixture')
    proposal={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
    revised,_=worker.build_candidate(MARKER+'\n## Machine topic\n\n'+source,proposal)
    calls=[]
    def request(item,key):
        calls.append(item['uid'])
        return {'state':'ready','usage':{'prompt_tokens':10,'completion_tokens':2},'unknown_usage':False,
                'elapsed_ms':1,'proposal':json.dumps(proposal),'candidate_hash':digest(revised),'error':''}
    monkeypatch.setattr(worker,'pilot_request',request)
    assert worker.run(site,editorial,job)['states']=={'ready':1}
    assert worker.run(site,editorial,job)['states']=={'ready':1} and calls==['p1']
    with sqlite3.connect(site) as db:db.execute("UPDATE problems SET statement='changed' WHERE problem_uid='p1'")
    with pytest.raises(ValueError):worker.preview(site,editorial,[job])


def test_damaged_title_uses_source_title(batch):
    site,editorial,_,source,_=batch
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET title=? WHERE uid='p1'",('broken\x08title',))
        db.execute("UPDATE editorial_history SET title=? WHERE uid='p1'",('broken\x08title',))
    item=worker.eligible(site,editorial,'p1')
    assert item['title']=='Source paper title' and item['title_origin']=='source'
    assert item['base'].endswith('\n\n'+source)


def test_previous_attempts_are_excluded_without_hiding_changed_input(batch,tmp_path):
    site,editorial,job,source,_=batch
    worker.create(site,editorial,job);ready(job,source)
    assert worker.create(site,editorial,tmp_path/'second.db',exclude_jobs=(job,))['prepared']==0
    with sqlite3.connect(job) as db:db.execute("UPDATE tasks SET draft_sha256='different'")
    assert worker.create(site,editorial,tmp_path/'third.db',exclude_jobs=(job,))['prepared']==1


def test_previous_renderer_attempt_still_excludes_same_source_but_not_apply(batch,tmp_path):
    site,editorial,job,source,_=batch
    worker.create(site,editorial,job);ready(job,source)
    with sqlite3.connect(job) as db:db.execute('UPDATE renderer_manifest SET sha256=?',('a'*64,))
    assert worker.create(site,editorial,tmp_path/'old.db',exclude_source_jobs=(job,))['prepared']==0
    with pytest.raises(ValueError,match='renderer'):
        worker.preview(site,editorial,[job])
    with sqlite3.connect(job) as db:db.execute("UPDATE renderer_manifest SET sha256='invalid'")
    with pytest.raises(ValueError,match='Excluded'):
        worker.create(site,editorial,tmp_path/'invalid.db',exclude_source_jobs=(job,))


def test_failed_history_write_rolls_back_current_draft(batch,tmp_path,monkeypatch):
    site,editorial,job,source,old=batch
    worker.create(site,editorial,job);ready(job,source)
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER abort_history BEFORE INSERT ON editorial_history BEGIN SELECT RAISE(ABORT,'test failure'); END")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError):
        worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(old,1)
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone()==(1,)


@pytest.mark.parametrize('kind',['machine_rewrite','json_escape_recovery','inline_double_escape_l187','json_math_opener_l187'])
def test_suspected_tab_draft_can_be_rebuilt_from_clean_source(batch,kind):
    site,editorial,job,source,_=batch
    damaged=MARKER+'\n## Machine topic\n\nMap $A \to B$.'
    provenance=json.dumps({'kind':kind})
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?,provenance=? WHERE uid=?',(damaged,provenance,'p1'))
        db.execute('UPDATE editorial_history SET markdown=?,provenance=? WHERE uid=?',(damaged,provenance,'p1'))
    assert worker.create(site,editorial,job)['prepared']==1
    assert worker.eligible(site,editorial,'p1')['base'].endswith(source)


def test_source_with_suspected_tab_is_not_used_as_clean_input(batch):
    site,editorial,job,_,_=batch
    source='Suppose x^2 \to y.'
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=? WHERE problem_uid=?',(source,'p1'))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?',(digest(source),digest(source)))
        db.execute('UPDATE editorial_history SET source_hash=?',(digest(source),))
    assert worker.create(site,editorial,job)['prepared']==0


def test_review_profile_rebuilds_flagged_machine_draft_and_keeps_findings(batch,tmp_path,monkeypatch):
    site,editorial,job,source,_=batch
    draft=MARKER+'\n## Machine topic\n\nAn inaccurate machine rewrite.'
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?',(draft,))
        db.execute('UPDATE editorial_history SET markdown=?',(draft,))
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with worker.profile_mode('needs-revision'):
        assert worker.create(site,editorial,job)['prepared']==1
        ready(job,source)
        report=worker.preview(site,editorial,[job])
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT markdown FROM editorial').fetchone()[0].endswith('Suppose $x^2$ is finite. Does y_1 equal 2?')
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_formula_warning_profile_rebuilds_only_a_confirmed_bad_machine_draft(batch,tmp_path,monkeypatch):
    site,editorial,job,source,_=batch
    draft=MARKER+'\n## Machine topic\n\nA problematic $\\unknownmacro$.'
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?',(draft,))
        db.execute('UPDATE editorial_history SET markdown=?',(draft,))
        db.execute('DELETE FROM editorial_machine_review')
        db.execute("INSERT INTO editorial_math_audit VALUES('p1',1,0,1,1)")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with worker.profile_mode('formula-warning'):
        assert worker.create(site,editorial,job)['prepared']==1
        ready(job,source)
        report=worker.preview(site,editorial,[job])
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT markdown FROM editorial').fetchone()[0].endswith('Suppose $x^2$ is finite. Does y_1 equal 2?')
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft


def test_formula_warning_profile_rechecks_the_actual_renderer_and_previous_source_receipts(batch,tmp_path):
    site,editorial,job,source,_=batch
    draft=MARKER+'\n## Machine topic\n\nA problematic $\\unknownmacro$.'
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?',(draft,))
        db.execute('UPDATE editorial_history SET markdown=?',(draft,))
        db.execute("INSERT INTO editorial_math_audit VALUES('p1',1,0,1,1)")
    with worker.profile_mode('needs-revision'):
        assert worker.create(site,editorial,job)['prepared']==1
        ready(job,source)
    with worker.profile_mode('formula-warning'):
        assert worker.create(site,editorial,tmp_path/'excluded.db',exclude_source_jobs=(job,))['prepared']==0
        healthy=MARKER+'\n## Machine topic\n\nA safe formula $x^2$.'
        with sqlite3.connect(editorial) as db:
            db.execute('UPDATE editorial SET markdown=?',(healthy,))
            db.execute('UPDATE editorial_history SET markdown=?',(healthy,))
        assert worker.create(site,editorial,tmp_path/'healthy.db')['prepared']==0


def test_review_profile_requires_current_review_and_rejects_manual_history(batch,tmp_path):
    site,editorial,job,source,_=batch
    draft=MARKER+'\n## Machine topic\n\nA rewrite.'
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=?',(draft,))
        db.execute('UPDATE editorial_history SET markdown=?',(draft,))
        db.execute('DELETE FROM editorial_machine_review')
    with worker.profile_mode('needs-revision'):
        assert worker.create(site,editorial,job)['prepared']==0
        with sqlite3.connect(editorial) as db:
            db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'model','needs_revision','check','{}')",(digest(source),))
            db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
        assert worker.create(site,editorial,tmp_path/'manual.db')['prepared']==0


def test_review_profile_skips_ascii_notation_that_tex_may_parse_differently():
    source='Use q^(e-1) = 0 and f_{n+1} = j_n o p_{c_n}. Also T_l - 1 - l<l> is considered. Let x_n ~ y_n and G_24 act.'
    base=MARKER+'\n## Topic\n\n'+source
    proposal={'math':[{'text':'q^(e-1) = 0','context':'Use q^(e-1) = 0'},
                      {'text':'f_{n+1} = j_n o p_{c_n}','context':'and f_{n+1} = j_n o p_{c_n}'},
                      {'text':'T_l - 1 - l<l>','context':'Also T_l - 1 - l<l> is considered.'},
                      {'text':'x_n ~ y_n','context':'Let x_n ~ y_n and'},
                      {'text':'G_24','context':'G_24 act.'}]}
    with worker.profile_mode('needs-revision'):
        assert worker.source_proposal(source,base,proposal)=={'math':[]}


def test_revalidate_preserves_original_receipt_without_model_call(batch,tmp_path):
    site,editorial,job,_,_=batch
    source='Suppose q^(e-1) = 0.'
    draft=MARKER+'\n## Machine topic\n\nA rewrite.'
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),draft))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),draft))
    with worker.profile_mode('needs-revision'):
        assert worker.create(site,editorial,job)['prepared']==1
        proposal={'math':[{'text':'q^(e-1) = 0','context':'Suppose q^(e-1) = 0.'}]}
        candidate,_=worker.build_candidate(MARKER+'\n## Machine topic\n\n'+source,proposal)
        with sqlite3.connect(job) as db:
            db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(candidate)))
        checked=tmp_path/'checked.db'
        result=worker.revalidate(site,editorial,job,checked)
        assert result=={'states':{'no_change':1},'filtered_expressions':1}
        with sqlite3.connect(job) as db:assert db.execute('SELECT state FROM tasks').fetchone()==('ready',)
        with sqlite3.connect(checked) as db:assert db.execute('SELECT state,attempts FROM tasks').fetchone()==('no_change',1)
