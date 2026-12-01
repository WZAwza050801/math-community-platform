import json
import sqlite3

import pytest

from scripts import research_format_apply_l188 as importer
from site_app.problem_editorial_store import MARKER, digest


def test_import_keeps_old_draft_and_concerns_and_is_repeatable(tmp_path,monkeypatch):
    site,editorial,job=(tmp_path/n for n in ('site.db','draft.db','job.db'))
    source='Original source.'
    old=MARKER+'\n## Example\n\nLet $x>0$. Does $x^2>0$ hold?'
    new=MARKER+'\n## Example\n\nLet $x>0$.\n\nDoes $x^2>0$ hold?'
    provenance=json.dumps({'kind':'machine_rewrite'})
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,statement TEXT)')
        db.execute('INSERT INTO problems VALUES(?,?)',('p1',source))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT,revision INTEGER,in_source INTEGER);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP);''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)',('p1',digest(source),digest(source),'Example',old,'pending_review',provenance,1,1))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)',('p1',1,digest(source),'Example',old,'pending_review',provenance))
        db.execute('INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,?,?,?)',('p1',1,digest(source),'model','needs_revision','question','{}'))
    with sqlite3.connect(job) as db:
        db.execute('CREATE TABLE manifest(model TEXT,prompt_version TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?)',(importer.MODEL,importer.PROMPT_VERSION))
        db.execute('CREATE TABLE tasks(kind TEXT,uid TEXT,source_hash TEXT,revision INTEGER,draft_sha256 TEXT,breaks_json TEXT,candidate_sha256 TEXT,input_tokens INTEGER,output_tokens INTEGER,state TEXT)')
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?)',('canonical','p1',digest(source),1,digest(old),json.dumps({'break_before':['Does $x^2>0$ hold?']}),digest(new),10,2,'ready'))
    backups=[]
    monkeypatch.setattr(importer,'backup',lambda *args:backups.append(args))
    report=importer.preview(site,editorial,[job])
    assert importer.apply(report,site,editorial,[job],tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['applied']==1
    assert importer.apply(report,site,editorial,[job],tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['already_applied']==1
    assert len(backups)==1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM editorial_history ORDER BY revision').fetchall()==[(1,old),(2,new)]
        assert db.execute("SELECT count(*) FROM editorial_machine_review WHERE revision=2 AND verdict='needs_revision'").fetchone()[0]==1
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)',('p1',3,digest(source),'Example',old,'pending_review',json.dumps({'kind':'manual'})))
    with pytest.raises(ValueError,match='Additional draft history'):
        importer.preview(site,editorial,[job])
    with sqlite3.connect(editorial) as db:
        db.execute('DELETE FROM editorial_history WHERE uid=? AND revision=?',('p1',3))
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',('changed',))
    with pytest.raises(ValueError):importer.apply(report,site,editorial,[job],tmp_path/'meta',tmp_path/'review',tmp_path/'next')
