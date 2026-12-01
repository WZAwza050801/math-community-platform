import json
import sqlite3

import pytest

from scripts import research_card_existing_topic_l188 as importer
from site_app.problem_editorial_store import MARKER, digest
from site_app.research_aux_math_l188 import renderer_sha256


@pytest.fixture
def batch(tmp_path):
    site, editorial, audit, job = (tmp_path / name for name in ('site.db', 'editorial.db', 'audit.db', 'job.db'))
    source = 'The paper studies stable commutator length in free groups. It considers the equation $x^2=1$.'
    uid = 'OP-123456'
    old = MARKER + '\n## ' + uid + '\n\n' + source.replace(' It ', '\n\nIt ')
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT,label TEXT,paper_status TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL,?,?)', (uid, source, 'problem', 'unknown'))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',
                   (uid, 1, digest(source), source, uid, old, 'machine', json.dumps({'kind':'l188_raw_math_boundaries_v1'})))
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)', (importer.SCAN_FORMAT, renderer_sha256()))
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT,source_hash TEXT,revision INTEGER,content_hash TEXT,
            kind TEXT,origin TEXT,fallbacks INTEGER,warning INTEGER,format_issue INTEGER,controls INTEGER,syntax_flag INTEGER,bare_macro_flag INTEGER)''')
        db.execute('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (uid,digest(source),1,digest(old),'draft','machine',0,0,0,0,0,0))
    return site,editorial,audit,job,uid,source,old


def accept(job, uid, source):
    title='Stable commutator length in free groups'
    _, generated=importer.topic.candidate(source, {'title':title})
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='ready',title=?,candidate_hash=?,input_tokens=100,output_tokens=10,attempts=1 WHERE uid=?",
                   (title,digest(generated),uid))
        db.execute('''CREATE TABLE topic_review(uid TEXT,source_hash TEXT,title TEXT,candidate_hash TEXT,model TEXT,
            prompt TEXT,state TEXT,reason TEXT,input_tokens INTEGER,output_tokens INTEGER,finished_at TEXT)''')
        db.execute('INSERT INTO topic_review VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                   (uid,digest(source),title,digest(generated),importer.MODEL,importer.REVIEW_PROMPT,'accept','Supported',80,8,'2026-11-30T00:00:00Z'))


def test_title_update_preserves_existing_body_history_and_replays(batch,tmp_path,monkeypatch):
    site,editorial,audit,job,uid,source,old=batch
    assert importer.create(site,editorial,audit,job)['prepared']==1
    accept(job,uid,source)
    monkeypatch.setattr(importer,'backup',lambda *args: None)
    report=importer.preview(site,editorial,[job])
    assert len(report['items'])==1
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        prior,new=db.execute('SELECT title,markdown,provenance FROM card_editorial_history ORDER BY revision').fetchall()
    assert prior[1]==old
    assert new[0]=='Stable commutator length in free groups'
    assert new[1].split('\n\n',1)[1]==old.split('\n\n',1)[1]
    assert json.loads(new[2])['kind']==importer.KIND


def test_manual_edit_or_changed_source_is_never_overwritten(batch,tmp_path):
    site,editorial,audit,job,uid,source,old=batch
    importer.create(site,editorial,audit,job)
    accept(job,uid,source)
    report=importer.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',
                   (uid,2,digest(source),source,'Human title',old,'manual','{}'))
    with pytest.raises(ValueError):
        importer.preview(site,editorial,[job])
    with pytest.raises(ValueError):
        importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')


def test_changed_source_or_missing_scan_is_not_selected(batch, tmp_path):
    site,editorial,audit,job,uid,source,_=batch
    with sqlite3.connect(site) as db:
        db.execute('UPDATE research_cards SET statement=? WHERE id=?',(source+' changed',uid))
    assert importer.create(site,editorial,audit,job)['prepared']==0
    with sqlite3.connect(site) as db:
        db.execute('UPDATE research_cards SET statement=? WHERE id=?',(source,uid))
    with sqlite3.connect(audit) as db:
        db.execute('UPDATE card_draft_scan SET content_hash=?',('0'*64,))
    assert importer.create(site,editorial,audit,tmp_path/'other.db')['prepared']==0


def test_review_mismatch_and_renderer_change_are_rejected(batch):
    site,editorial,audit,job,uid,source,_=batch
    importer.create(site,editorial,audit,job)
    accept(job,uid,source)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE topic_review SET title='Altered title'")
    with pytest.raises(ValueError): importer.preview(site,editorial,[job])


@pytest.mark.parametrize('title', ['Stable commutator length and x^2 in free groups',
                                  'Stable commutator length in A1 groups'])
def test_title_with_unrendered_formula_is_skipped(batch, title):
    site,editorial,audit,job,uid,source,_=batch
    importer.create(site,editorial,audit,job)
    accept(job,uid,source)
    _, markdown=importer.topic.candidate(source, {'title':title})
    with sqlite3.connect(job) as db:
        db.execute('UPDATE tasks SET title=?,candidate_hash=?',(title,digest(markdown)))
        db.execute('UPDATE topic_review SET title=?,candidate_hash=?',(title,digest(markdown)))
    report=importer.preview(site,editorial,[job])
    assert report['items']==[] and report['unsafe_titles']==1
    with sqlite3.connect(job) as db:
        db.execute("UPDATE topic_review SET title=(SELECT title FROM tasks LIMIT 1)")
        db.execute("UPDATE manifest SET renderer_sha256='changed'")
    with pytest.raises(ValueError): importer.preview(site,editorial,[job])


def test_generation_and_review_bind_current_draft_and_reuse_receipts(batch, monkeypatch):
    site,editorial,audit,job,uid,source,old=batch
    importer.create(site,editorial,audit,job)
    monkeypatch.setenv('DEEPSEEK_API_KEY','fixture')
    title='Stable commutator length in free groups'
    _, generated=importer.topic.candidate(source, {'title':title})
    calls=[]
    def generate(uid, source, label, status, key):
        calls.append('generate')
        return {'state':'ready','usage':{'prompt_tokens':10,'completion_tokens':2},'unknown_usage':False,
                'elapsed_ms':1,'title':title,'candidate_hash':digest(generated),'error':''}
    def check(*args):
        calls.append('review')
        return {'state':'accept','reason':'supported','input_tokens':10,'output_tokens':2,'unknown_usage':0}
    monkeypatch.setattr(importer.base,'_request',generate)
    monkeypatch.setattr(importer.review,'_request',check)
    assert importer.run(site,editorial,job)['states']=={'ready':1}
    assert importer.run_review(site,editorial,job)['states']=={'accept':1}
    assert importer.run(site,editorial,job)['states']=={'ready':1}
    assert importer.run_review(site,editorial,job)['states']=={'accept':1}
    assert calls==['generate','review']
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE card_editorial_history SET markdown=?', (old+' changed',))
    with importer.bound_loader(job):
        with pytest.raises(ValueError): importer.base._load(site,editorial,uid,digest(source))


def test_later_insert_failure_rolls_back_entire_batch(batch,tmp_path,monkeypatch):
    site,editorial,audit,job,uid,source,old=batch
    uid2='OP-456789'
    old2=old.replace(uid,uid2,1)
    with sqlite3.connect(site) as db:
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL,?,?)',(uid2,source,'problem','unknown'))
    with sqlite3.connect(editorial) as db:
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',
                   (uid2,1,digest(source),source,uid2,old2,'machine',json.dumps({'kind':'l188_raw_math_boundaries_v1'})))
    with sqlite3.connect(audit) as db:
        db.execute('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (uid2,digest(source),1,digest(old2),'draft','machine',0,0,0,0,0,0))
    assert importer.create(site,editorial,audit,job)['prepared']==2
    accept(job,uid,source)
    with sqlite3.connect(job) as db:
        row=db.execute('SELECT title,candidate_hash FROM tasks WHERE uid=?',(uid,)).fetchone()
        db.execute("UPDATE tasks SET state='ready',title=?,candidate_hash=? WHERE uid=?",(*row,uid2))
        review=db.execute('SELECT source_hash,title,candidate_hash,model,prompt,state,reason,input_tokens,output_tokens,finished_at FROM topic_review WHERE uid=?',(uid,)).fetchone()
        db.execute('INSERT INTO topic_review VALUES(?,?,?,?,?,?,?,?,?,?,?)',(uid2,*review))
    report=importer.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER fail_second BEFORE INSERT ON card_editorial_history WHEN NEW.card_id='OP-456789' AND NEW.revision=2 BEGIN SELECT RAISE(ABORT,'injected'); END")
    monkeypatch.setattr(importer,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError):
        importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT count(*) FROM card_editorial_history WHERE revision=2').fetchone()[0]==0
