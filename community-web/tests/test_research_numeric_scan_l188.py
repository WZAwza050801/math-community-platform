import sqlite3

import pytest

from scripts.research_numeric_scan_l188 import number_hints,scan
from site_app.problem_editorial_store import MARKER,digest


def test_literal_number_comparison_is_a_hint_not_mathematical_equivalence():
    assert number_hints('Assume n>=2 and p=5.','Assume n>=2.')==(['5'],[])
    assert number_hints(r'Value $\frac{1}{2}$.','Value 0.5.')==(['1','2'],['0.5'])
    assert number_hints('n2, n_2 and n_12','n2, n_2')==(['12'],[])
    assert number_hints('0.33R and 6z','0.33R and 6z')==([],[])
    assert number_hints('No number here.',MARKER+'\n## Title\n\nNo number here.')==([],[])
    with pytest.raises(ValueError):number_hints('9'*129,'')


def test_scan_binds_source_and_draft_and_excludes_mismatch(tmp_path):
    site,editorial,output=(tmp_path/n for n in ('site.db','draft.db','audit.db'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,statement TEXT)')
        db.executemany('INSERT INTO problems VALUES(?,?)',[('a','For n=2 and p=5.'),('b','Changed to n=3.')])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,markdown TEXT,in_source INTEGER,status TEXT)')
        db.executemany('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)',[
            ('a',1,digest('For n=2 and p=5.'),digest('For n=2 and p=5.'),'For n=2.',1,'pending_review'),
            ('b',1,digest('old'),digest('old'),'old',1,'pending_review')])
    result=scan(site,editorial,output)
    assert result['scanned']==1 and result['missing_hints']==1 and result['source_or_draft_mismatch']==1
    with sqlite3.connect(output) as db:
        assert db.execute('SELECT uid,revision,missing_json FROM numeric_hints').fetchone()==('a',1,'["5"]')
    with pytest.raises(FileExistsError):scan(site,editorial,output)
