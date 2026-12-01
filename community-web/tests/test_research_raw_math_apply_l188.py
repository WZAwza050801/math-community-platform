import json
import sqlite3

import pytest

from scripts import research_raw_math_apply_l188 as importer
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256


def test_source_bound_import_is_atomic_and_repeatable(tmp_path,monkeypatch):
    site,editorial,job=(tmp_path/name for name in ('site.db','editorial.db','job.db'))
    original=r'Is \alpha>0?'
    proposal=json.dumps({'math':[r'\alpha>0']})
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL)',('card-1',original))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE manifest(model TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?)',(importer.MODEL,renderer_sha256()))
        db.execute('CREATE TABLE tasks(uid TEXT,source_hash TEXT,proposal TEXT,candidate_hash TEXT,input_tokens INTEGER,output_tokens INTEGER,state TEXT)')
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?)',('card-1',digest(original),proposal,digest(r'Is $\alpha>0$?'),100,10,'ready'))
    backups=[]
    monkeypatch.setattr(importer,'backup',lambda *args:backups.append(args))
    report=importer.preview(site,editorial,job)
    assert len(report['items'])==1
    result=importer.apply(report,site,editorial,job,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')
    assert result['applied']==1
    assert importer.apply(report,site,editorial,job,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['already_applied']==1
    assert len(backups)==1
    with sqlite3.connect(editorial) as db:
        row=db.execute('SELECT source_text,markdown,origin FROM card_editorial_history').fetchone()
        assert row[0]==original and row[1].endswith(r'Is $\alpha>0$?') and row[2]=='machine'
    with sqlite3.connect(site) as db:db.execute('UPDATE research_cards SET statement=?',('changed',))
    with pytest.raises(ValueError):importer.apply(report,site,editorial,job,tmp_path/'meta',tmp_path/'review',tmp_path/'new-backup')
