import hashlib
import json
import sqlite3

import pytest

from scripts.research_macro_evidence_queue_l188 import analyze
from site_app.problem_editorial_store import digest


def test_queue_deduplicates_papers_and_ignores_restored_or_pinned_history(tmp_path):
    site, editorial, cache = tmp_path/'site.sqlite', tmp_path/'editorial.sqlite', tmp_path/'cache'
    cache.mkdir(); paper=b'paper'; checksum=hashlib.sha256(paper).hexdigest()
    (cache/'2401.00001.tex').write_bytes(paper)
    original='Source'; sh=digest(original)
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT);')
        for uid in ('p1','p2','p3','p4'):
            db.execute('INSERT INTO problems VALUES(?,?)',(uid,original))
            db.execute('INSERT INTO sources VALUES(?,?)',(uid,'https://arxiv.org/abs/2401.00001'))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,in_source INTEGER,markdown TEXT,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,markdown TEXT,provenance TEXT);''')
        macro=json.dumps({'kind':'source_macro_exact_l187','arxiv':'2401.00001','source_sha256':checksum})
        restore=json.dumps({'kind':'l188_incomplete_macro_restore_v1'})
        pinned=json.dumps({'kind':'source_macro_exact_l188_batch_v1','arxiv':'2401.00001','paper_sha256':checksum,'paper_evidence':{'format':'l188-arxiv-source-v1'}})
        for uid in ('p1','p2','p3','p4'):
            current=restore if uid=='p3' else pinned if uid=='p4' else macro
            rev=2 if uid=='p3' else 1
            db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)',(uid,rev,sh,sh,1,'draft',current))
            db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?)',(uid,1,sh,'draft',pinned if uid=='p4' else macro))
            if uid=='p3':db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?)',(uid,2,sh,'draft',restore))
    report=analyze(site,editorial,cache)
    assert report['affected_problem_count']==2 and report['paper_cache_pairs']==1
    assert report['items'][0]['problem_count']==2 and report['items'][0]['cache_state']=='matches_recorded_hash'
    assert report['items'][0]['active_input_hint'] is False
    assert [r['uid'] for r in report['items'][0]['references']]==['p1','p2']
    assert all(r['paper_link_matches'] for r in report['items'][0]['references'])
    (cache/'2401.00001.tex').write_bytes(b'changed')
    assert analyze(site,editorial,cache)['items'][0]['cache_state']=='different_hash'
    assert analyze(site,editorial,cache)['items'][0]['active_input_hint'] is None
    raw = b'% \\input{ignored}\n\\input xy\n'
    (cache/'2401.00001.tex').write_bytes(raw)
    macro = json.dumps({'kind':'source_macro_exact_l187','arxiv':'2401.00001','source_sha256':hashlib.sha256(raw).hexdigest()})
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET provenance=? WHERE uid IN ('p1','p2')",(macro,))
        db.execute("UPDATE editorial_history SET provenance=? WHERE uid IN ('p1','p2')",(macro,))
    assert analyze(site,editorial,cache)['items'][0]['active_input_hint'] is True


def test_queue_refuses_live_wal_and_preserves_invalid_references(tmp_path):
    site, editorial, cache = tmp_path/'site.sqlite', tmp_path/'editorial.sqlite', tmp_path/'cache'
    cache.mkdir(); sh=digest('Source'); bad=json.dumps({'kind':'source_macro_l186','arxiv':'../escape','source_sha256':'bad'})
    with sqlite3.connect(site) as db:
        db.executescript("CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT); INSERT INTO problems VALUES('p','Source');")
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,in_source INTEGER,markdown TEXT,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,markdown TEXT,provenance TEXT);''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)',('p',1,sh,sh,1,'draft',bad))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?)',('p',1,sh,'draft',bad))
    report=analyze(site,editorial,cache)
    assert report['affected_problem_count']==1 and report['paper_cache_pairs']==0
    assert report['invalid_references'][0]['uid']=='p'
    (tmp_path/'site.sqlite-wal').write_bytes(b'pending')
    with pytest.raises(ValueError,match='live WAL'):analyze(site,editorial,cache)
