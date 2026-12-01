import json
import sqlite3

from scripts import research_card_topic_review_l188 as review
from scripts.research_card_topic_pilot_l188 import candidate, PROMPT
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256


def test_review_persists_usage_and_never_repeats_completed_calls(tmp_path, monkeypatch):
    job = tmp_path/'job.sqlite'
    source = 'The paper studies stable commutator length in free groups.'
    title = 'Stable commutator length in free groups'
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE tasks(uid TEXT,source_hash TEXT,state TEXT,title TEXT,candidate_hash TEXT)')
        db.execute('CREATE TABLE manifest(model TEXT,prompt TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (review.base.MODEL, PROMPT, renderer_sha256()))
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?)', ('c1', digest(source), 'ready', title, digest(candidate(source, {'title': title})[1])))
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture')
    monkeypatch.setattr(review.base, '_load', lambda *args: (source, 'real_open', 'open_at_paper_time'))
    calls = []
    def request(*args):
        calls.append(1)
        return {'state':'accept','reason':'subject matches','input_tokens':10,'output_tokens':3,'unknown_usage':0}
    monkeypatch.setattr(review, '_request', request)
    result = review.run(tmp_path/'site', tmp_path/'editorial', job)
    assert result['states'] == {'accept': 1} and len(calls) == 1
    assert review.run(tmp_path/'site', tmp_path/'editorial', job)['states'] == {'accept': 1}
    assert len(calls) == 1
    with sqlite3.connect(job) as db:
        state, saved_title, notes, usage, finished = db.execute('SELECT state,title,reason,input_tokens,finished_at FROM topic_review').fetchone()
        assert (state,saved_title,notes,usage) == ('accept',title,'subject matches',10)
        assert finished


def test_stale_source_is_never_sent_for_review(tmp_path, monkeypatch):
    job = tmp_path/'job.sqlite'
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE tasks(uid TEXT,source_hash TEXT,state TEXT,title TEXT,candidate_hash TEXT)')
        db.execute('CREATE TABLE manifest(model TEXT,prompt TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (review.base.MODEL, PROMPT, renderer_sha256()))
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?)', ('c1', 'old', 'ready', 'Some title', 'old'))
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture')
    monkeypatch.setattr(review.base, '_load', lambda *args: (_ for _ in ()).throw(ValueError('stale')))
    monkeypatch.setattr(review, '_request', lambda *args: (_ for _ in ()).throw(AssertionError('must not call')))
    assert review.run(tmp_path/'site', tmp_path/'editorial', job)['states'] == {'stale': 1}


def test_uncertain_review_retries_only_when_requested_and_keeps_usage(tmp_path, monkeypatch):
    job = tmp_path/'job.sqlite'
    source = 'The paper studies stable commutator length in free groups.'
    title = 'Stable commutator length in free groups'
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE tasks(uid TEXT,source_hash TEXT,state TEXT,title TEXT,candidate_hash TEXT)')
        db.execute('CREATE TABLE manifest(model TEXT,prompt TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (review.base.MODEL, PROMPT, renderer_sha256()))
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?)', ('c1', digest(source), 'ready', title, digest(candidate(source, {'title':title})[1])))
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture')
    monkeypatch.setattr(review.base, '_load', lambda *args: (source, 'real_open', 'open_at_paper_time'))
    results = iter([{'state':'uncertain','reason':'network','input_tokens':5,'output_tokens':0,'unknown_usage':1},
                    {'state':'accept','reason':'matches','input_tokens':10,'output_tokens':3,'unknown_usage':0}])
    monkeypatch.setattr(review, '_request', lambda *args: next(results))
    assert review.run(tmp_path/'site', tmp_path/'editorial', job)['states'] == {'uncertain':1}
    assert review.run(tmp_path/'site', tmp_path/'editorial', job)['states'] == {'uncertain':1}
    assert review.run(tmp_path/'site', tmp_path/'editorial', job, retry_uncertain=True)['states'] == {'accept':1}
    with sqlite3.connect(job) as db:
        assert db.execute('SELECT attempts,input_tokens,output_tokens,unknown_usage FROM topic_review').fetchone() == (2,15,3,1)


def test_existing_review_receipt_is_migrated_without_another_call(tmp_path, monkeypatch):
    job = tmp_path/'job.sqlite'
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE tasks(uid TEXT,source_hash TEXT,state TEXT,title TEXT,candidate_hash TEXT)')
        db.execute('CREATE TABLE manifest(model TEXT,prompt TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (review.base.MODEL, PROMPT, renderer_sha256()))
        db.execute("INSERT INTO tasks VALUES('c1','hash','ready','title','candidate')")
        db.execute('''CREATE TABLE topic_review(uid TEXT PRIMARY KEY,source_hash TEXT,title TEXT,candidate_hash TEXT,
            model TEXT,prompt TEXT,state TEXT,reason TEXT,input_tokens INTEGER,output_tokens INTEGER,unknown_usage INTEGER,
            started_at TEXT,finished_at TEXT)''')
        db.execute("INSERT INTO topic_review VALUES(?,?,?,?,?,?,'accept','ok',10,2,0,'start','finish')",
                   ('c1','hash','title','candidate',review.base.MODEL,review.REVIEW_PROMPT))
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture')
    monkeypatch.setattr(review, '_request', lambda *args: (_ for _ in ()).throw(AssertionError('must not call')))
    assert review.run(tmp_path/'site', tmp_path/'editorial', job)['states'] == {'accept':1}
    with sqlite3.connect(job) as db:
        assert db.execute('SELECT attempts,input_tokens,output_tokens FROM topic_review').fetchone() == (1,10,2)
