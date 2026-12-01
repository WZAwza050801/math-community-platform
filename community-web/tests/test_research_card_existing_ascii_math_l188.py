import json
import sqlite3

import pytest

from scripts import research_card_existing_ascii_math_l188 as worker
from site_app.problem_editorial_store import MARKER, digest
from site_app.research_aux_math_l188 import renderer_sha256


@pytest.fixture
def batch(tmp_path):
    site, editorial, audit, job = (tmp_path / n for n in ('site.db','editorial.db','audit.db','job.db'))
    source='Suppose x^2 is finite. The problem studies this expression in a mathematical setting.'
    old=MARKER+'\n## Mathematical setting\n\n'+source
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT,label TEXT,paper_status TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,NULL,?,?)',[(u,source,'question','unknown') for u in ('c1','c2')])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.executemany('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',[
            (u,1,digest(source),source,'Mathematical setting',old,'machine',json.dumps({'kind':'l188_existing_machine_topic_label_v1'})) for u in ('c1','c2')])
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(worker.SCAN_FORMAT,renderer_sha256()))
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT,source_hash TEXT,revision INTEGER,content_hash TEXT,
            kind TEXT,origin TEXT,fallbacks INTEGER,warning INTEGER,format_issue INTEGER,controls INTEGER,syntax_flag INTEGER,bare_macro_flag INTEGER)''')
        db.executemany('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',[
            (u,digest(source),1,digest(old),'draft','machine',0,0,0,0,0,0) for u in ('c1','c2')])
    return site,editorial,audit,job,source,old


def ready(job, source, old):
    proposal={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
    revised, expressions=worker.build_candidate(old,proposal)
    assert expressions==['x^2']
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,input_tokens=10,output_tokens=2,attempts=1",
                   (json.dumps(proposal),digest(revised)))


def test_source_exact_candidates_keep_body_and_replay(batch,tmp_path,monkeypatch):
    site,editorial,audit,job,source,old=batch
    assert worker.create(site,editorial,audit,job)['prepared']==2
    ready(job,source,old)
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    report=worker.preview(site,editorial,[job])
    assert len(report['items'])==2
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==2
    assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==2
    with sqlite3.connect(editorial) as db:
        rows=db.execute("SELECT source_text,title,markdown,provenance FROM card_editorial_history WHERE card_id='c1' ORDER BY revision").fetchall()
    assert rows[0][2]==old and rows[1][0:2]==(source,'Mathematical setting')
    assert rows[1][2].replace('$','')==old and '$x^2$' in rows[1][2]
    assert json.loads(rows[1][3])['machine_topic'] is True


def test_unmatched_source_and_partial_expressions_are_not_promoted():
    old=MARKER+'\n## Topic\n\nSuppose x^2 is finite.'
    proposed={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
    assert worker.filter_source_exact('A different source.',old,proposed)=={'math':[]}
    bad={'math':[{'text':'x^2','context':'Suppose x^2+y is finite.'}]}
    old2=MARKER+'\n## Topic\n\nSuppose x^2+y is finite.'
    assert worker.filter_source_exact('Suppose x^2+y is finite.',old2,bad)=={'math':[]}
    source='Consider U_h = U(h) x U(h + h_0) as a group.'
    old3=MARKER+'\n## Topic\n\n'+source
    ambiguous={'math':[{'text':'U_h = U(h) x U(h + h_0)','context':source}]}
    assert worker.filter_source_exact(source,old3,ambiguous)=={'math':[]}


def test_changed_source_manual_history_and_stale_scan_are_rejected(batch,tmp_path):
    site,editorial,audit,job,source,old=batch
    worker.create(site,editorial,audit,job)
    ready(job,source,old)
    with sqlite3.connect(editorial) as db:
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',
                   ('c1',2,digest(source),source,'Human',old,'manual','{}'))
    with pytest.raises(ValueError): worker.preview(site,editorial,[job])
    with sqlite3.connect(audit) as db: db.execute("UPDATE scan_manifest SET renderer_sha256='stale'")
    with pytest.raises(ValueError): worker.create(site,editorial,audit,tmp_path/'stale.db')


def test_failed_later_insert_rolls_back(batch,tmp_path,monkeypatch):
    site,editorial,audit,job,source,old=batch
    worker.create(site,editorial,audit,job);ready(job,source,old)
    report=worker.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER fail_second BEFORE INSERT ON card_editorial_history WHEN NEW.card_id='c2' AND NEW.revision=2 BEGIN SELECT RAISE(ABORT,'injected'); END")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError): worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db: assert db.execute('SELECT count(*) FROM card_editorial_history WHERE revision=2').fetchone()[0]==0


def test_worker_reuses_receipt_and_refuses_changed_draft(batch,monkeypatch):
    site,editorial,audit,job,source,old=batch
    worker.create(site,editorial,audit,job)
    monkeypatch.setenv('DEEPSEEK_API_KEY','fixture')
    proposal={'math':[{'text':'x^2','context':'Suppose x^2 is finite.'}]}
    new,_=worker.build_candidate(old,proposal)
    calls=[]
    def request(item,key):
        calls.append(item['uid'])
        return {'state':'ready','usage':{'prompt_tokens':10,'completion_tokens':2},'unknown_usage':False,
                'elapsed_ms':1,'proposal':json.dumps(proposal),'candidate_hash':digest(new),'error':''}
    monkeypatch.setattr(worker,'pilot_request',request)
    assert worker.run(site,editorial,job)['states']=={'ready':2}
    assert worker.run(site,editorial,job)['states']=={'ready':2}
    assert sorted(calls)==['c1','c2']
    with sqlite3.connect(editorial) as db:db.execute("UPDATE card_editorial_history SET markdown=markdown || ' changed' WHERE card_id='c1'")
    with pytest.raises(ValueError):worker.preview(site,editorial,[job])


def test_revalidate_preserves_original_receipt_and_filters_newly_unsafe(batch,tmp_path):
    site,editorial,audit,job,source,old=batch
    worker.create(site,editorial,audit,job)
    ready(job,source,old)
    revised=tmp_path/'filtered.db'
    assert worker.revalidate(site,editorial,job,revised)['states']=={'ready':2}
    assert worker.preview(site,editorial,[revised])==worker.preview(site,editorial,[job])
    with sqlite3.connect(job) as db:
        assert db.execute("SELECT count(*) FROM tasks WHERE state='ready'").fetchone()[0]==2
    with pytest.raises(ValueError): worker.revalidate(site,editorial,job,revised)
