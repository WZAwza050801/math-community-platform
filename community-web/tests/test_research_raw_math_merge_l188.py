import sqlite3

import pytest

from scripts.research_raw_math_merge_l188 import merge


def make_job(path,uid,state='ready',prompt='v1'):
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE tasks(uid TEXT PRIMARY KEY,state TEXT,attempts INTEGER,input_tokens INTEGER,output_tokens INTEGER,unknown_usage INTEGER)')
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?)',(uid,state,1,10,2,0))
        db.execute('CREATE TABLE manifest(model TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO manifest VALUES(?,?)',('model','renderer'))
        db.execute('CREATE TABLE prompt_manifest(version TEXT)')
        db.execute('INSERT INTO prompt_manifest VALUES(?)',(prompt,))


def test_merge_disjoint_complete_jobs_without_repeating_calls(tmp_path):
    a,b,out=(tmp_path/n for n in ('a.db','b.db','out.db'))
    make_job(a,'a');make_job(b,'b','no_change')
    result=merge([a,b],out)
    assert result['tasks']==2 and result['states']=={'ready':1,'no_change':1}
    assert result['usage']==(2,20,4,0)
    with sqlite3.connect(a) as db:assert db.execute('select count(*) from tasks').fetchone()[0]==1


@pytest.mark.parametrize('uid,state,prompt',[('a','ready','v1'),('b','pending','v1'),('b','ready','v2')])
def test_rejects_conflicts_or_incomplete_jobs(tmp_path,uid,state,prompt):
    a,b,out=(tmp_path/n for n in ('a.db','b.db','out.db'))
    make_job(a,'a');make_job(b,uid,state,prompt)
    with pytest.raises(ValueError):merge([a,b],out)
    assert not out.exists()
