import sqlite3

import pytest

from scripts import research_card_topic_apply_l188 as importer
from scripts.research_card_topic_pilot_l188 import PROMPT, candidate
from scripts.research_card_topic_review_l188 import REVIEW_PROMPT
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256


def fixture(tmp_path):
    site, editorial, job = (tmp_path/name for name in ('site.db','editorial.db','job.db'))
    source = r'The paper studies stable commutator length in free groups. Formula $x^2$.'
    title = 'Stable commutator length in free groups'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,NULL)', [('c1',source),('c2',source)])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE manifest(model TEXT,prompt TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (importer.MODEL,PROMPT,renderer_sha256()))
        db.execute('CREATE TABLE tasks(uid TEXT,source_hash TEXT,state TEXT,title TEXT,candidate_hash TEXT,input_tokens INTEGER,output_tokens INTEGER)')
        db.execute('CREATE TABLE topic_review(uid TEXT,source_hash TEXT,title TEXT,candidate_hash TEXT,model TEXT,prompt TEXT,state TEXT,reason TEXT,input_tokens INTEGER,output_tokens INTEGER,finished_at TEXT)')
        sha, draft = digest(source), digest(candidate(source, {'title': title})[1])
        db.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)', [('c1',sha,'ready',title,draft,100,10),('c2',sha,'ready',title,draft,100,10)])
        db.executemany('INSERT INTO topic_review VALUES(?,?,?,?,?,?,?,?,?,?,?)', [
            ('c1',sha,title,draft,importer.MODEL,REVIEW_PROMPT,'accept','topic matches',80,8,'2026-11-30T00:00:00Z'),
            ('c2',sha,title,draft,importer.MODEL,REVIEW_PROMPT,'reject','too broad',80,8,'2026-11-30T00:00:00Z')])
    return site, editorial, job, source


def test_import_is_version_bound_preserves_source_and_is_idempotent(tmp_path, monkeypatch):
    site, editorial, job, source = fixture(tmp_path)
    monkeypatch.setattr(importer,'backup',lambda *args: None)
    report = importer.preview(site,editorial,[job])
    assert len(report['items']) == 1 and report['items'][0]['uid'] == 'c1'
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup')['applied'] == 1
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup2')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        row = db.execute('SELECT source_text,markdown,origin,provenance FROM card_editorial_history').fetchone()
        assert row[0] == source and row[1].endswith('\n\n'+source) and row[2] == 'machine'
        assert importer.KIND in row[3] and REVIEW_PROMPT in row[3]
    with sqlite3.connect(site) as db:
        db.execute("UPDATE research_cards SET statement='changed' WHERE id='c1'")
    with pytest.raises(ValueError):
        importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup3')


def test_mismatched_review_is_rejected_and_existing_drafts_are_preserved(tmp_path):
    site, editorial, job, source = fixture(tmp_path)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE topic_review SET title='changed' WHERE uid='c1'")
    with pytest.raises(ValueError):
        importer.preview(site,editorial,[job])
    with sqlite3.connect(job) as db:
        db.execute("UPDATE topic_review SET title=(SELECT title FROM tasks WHERE uid='c1') WHERE uid='c1'")
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO card_editorial_history VALUES('c1',1,'hash','old','manual','old','manual','{}')")
    report = importer.preview(site,editorial,[job])
    assert report['items'] == [] and report['skipped'] == 1


def test_import_write_failure_rolls_back_the_entire_batch(tmp_path, monkeypatch):
    site, editorial, job, _ = fixture(tmp_path)
    with sqlite3.connect(job) as db:
        db.execute("UPDATE topic_review SET state='accept' WHERE uid='c2'")
    report = importer.preview(site, editorial, [job])
    assert len(report['items']) == 2
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER stop_second BEFORE INSERT ON card_editorial_history WHEN NEW.card_id='c2' BEGIN SELECT RAISE(ABORT,'injected'); END")
    monkeypatch.setattr(importer, 'backup', lambda *args: None)
    with pytest.raises(sqlite3.IntegrityError):
        importer.apply(report, site, editorial, [job], tmp_path/'m', tmp_path/'r', tmp_path/'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT count(*) FROM card_editorial_history').fetchone()[0] == 0
