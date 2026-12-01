import json
import sqlite3

import pytest

from scripts import research_card_paragraph_apply_l188 as importer
from scripts.research_format_pilot_l188 import MODEL, PROMPT_VERSION, build_candidate
from site_app.problem_editorial_store import MARKER, digest


def fixture(tmp_path):
    site, editorial, job = (tmp_path / name for name in ('site.db','editorial.db','job.db'))
    source = ('The source describes the mathematical setting and its assumptions carefully. ' * 4
              + 'The paper records a second observation; ' + 'there is a longer continuation about the same point. '
              + 'Finally the paper discusses the specific question and its limitations. ' * 4)
    title = 'A mathematical topic'
    old = MARKER+'\n## '+title+'\n\n'+source
    anchors = {'break_before':['The paper records a second observation;', 'there is a longer continuation about the same point.']}
    # The first anchor occurs several times in the repeated introduction only if chosen incorrectly.
    raw = json.dumps(anchors)
    full = build_candidate(old,anchors)
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,NULL)', [('c1',source),('c2',source)])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.executemany('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)', [
            (uid,1,digest(source),source,title,old,'machine',json.dumps({'kind':'l188_machine_topic_label_v1'})) for uid in ('c1','c2')])
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE manifest(model TEXT,prompt_version TEXT,created_at TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)',(MODEL,PROMPT_VERSION,'time'))
        db.execute('''CREATE TABLE tasks(kind TEXT,uid TEXT,source_hash TEXT,revision INTEGER,draft_sha256 TEXT,
            breaks_json TEXT,candidate_sha256 TEXT,input_tokens INTEGER,output_tokens INTEGER,updated_at TEXT,state TEXT)''')
        db.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)',[
            ('card',uid,digest(source),1,digest(old),raw,digest(full),100,10,'2026-11-30T00:00:00Z','ready') for uid in ('c1','c2')])
    return site, editorial, job, source, old


def test_sentence_filter_preserves_original_and_drops_semicolon(tmp_path,monkeypatch):
    site,editorial,job,source,old=fixture(tmp_path)
    monkeypatch.setattr(importer,'backup',lambda *args:None)
    report=importer.preview(site,editorial,[job])
    assert len(report['items'])==2 and all(item['breaks']==1 for item in report['items'])
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup')['applied']==2
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup2')['already_applied']==2
    with sqlite3.connect(editorial) as db:
        row=db.execute("SELECT source_text,markdown,provenance FROM card_editorial_history WHERE card_id='c1' AND revision=2").fetchone()
        assert row[0]==source and row[1].replace('\n\nThe paper records',' The paper records')==old
        assert 'observation; there is' in row[1] and importer.KIND in row[2]
        assert db.execute("SELECT markdown FROM card_editorial_history WHERE card_id='c1' AND revision=1").fetchone()[0]==old
    with sqlite3.connect(site) as db:
        db.execute("UPDATE research_cards SET statement='changed' WHERE id='c1'")
    with pytest.raises(ValueError):
        importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup3')


def test_atomic_rollback_and_no_manual_overwrite(tmp_path,monkeypatch):
    site,editorial,job,_,_=fixture(tmp_path)
    monkeypatch.setattr(importer,'backup',lambda *args:None)
    report=importer.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER stop_second BEFORE INSERT ON card_editorial_history WHEN NEW.card_id='c2' AND NEW.revision=2 BEGIN SELECT RAISE(ABORT,'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT count(*) FROM card_editorial_history WHERE revision=2').fetchone()[0]==0


def test_manual_or_changed_current_draft_prevents_import(tmp_path):
    site,editorial,job,source,old=fixture(tmp_path)
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)",
                   ('c1',2,digest(source),source,'User title',old,'manual','{}'))
    with pytest.raises(ValueError, match='changed'):
        importer.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT title,origin FROM card_editorial_history WHERE card_id='c1' AND revision=2").fetchone()==('User title','manual')


def test_other_known_machine_draft_can_be_paragraphized_without_changing_content(tmp_path, monkeypatch):
    site, editorial, job, source, old = fixture(tmp_path)
    changed = old.replace('mathematical setting', '$mathematical$ setting')
    proposal = {'break_before':['The paper records a second observation;']}
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE card_editorial_history SET markdown=?,provenance=? WHERE card_id='c1'", (changed, json.dumps({'kind':'l188_raw_math_boundaries_v1'})))
    with sqlite3.connect(job) as db:
        db.execute("DELETE FROM tasks WHERE uid='c2'")
        db.execute("UPDATE tasks SET draft_sha256=?,breaks_json=?,candidate_sha256=? WHERE uid='c1'",
                   (digest(changed),json.dumps(proposal),digest(build_candidate(changed,proposal))))
    monkeypatch.setattr(importer,'backup',lambda *args:None)
    report=importer.preview(site,editorial,[job])
    assert len(report['items'])==1
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup')['applied']==1
    assert importer.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'backup2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        new=db.execute("SELECT markdown FROM card_editorial_history WHERE card_id='c1' AND revision=2").fetchone()[0]
    assert new.replace('\n\nThe paper records',' The paper records')==changed


def test_unknown_machine_provenance_is_not_accepted(tmp_path):
    site,editorial,job,_,_=fixture(tmp_path)
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE card_editorial_history SET provenance=? WHERE card_id='c1'", (json.dumps({'kind':'unknown'}),))
    with pytest.raises(ValueError, match='supported machine'):
        importer.preview(site,editorial,[job])
