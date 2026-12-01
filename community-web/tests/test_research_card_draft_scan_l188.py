import sqlite3

import pytest

from scripts import research_card_draft_scan_l188 as scan
from site_app.problem_editorial_store import MARKER, digest


def test_syntax_scan_flags_unrecognized_math_and_delimiters():
    assert scan.syntax_flags(r'Outside \partial and $x$') == (False, True)
    assert scan.syntax_flags(r'Inside $\partial_x f$') == (False, False)
    assert scan.syntax_flags(r'Unclosed $\partial_x f') == (True, False)


def test_scan_binds_current_draft_and_falls_back_for_changed_source(tmp_path, monkeypatch):
    site, editorial, output = (tmp_path / n for n in ('site.db','draft.db','audit.db'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,?)', [('a','original',None),('b','changed',None),('c','linked','p')])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,markdown TEXT,origin TEXT)')
        db.executemany('INSERT INTO card_editorial_history VALUES(?,?,?,?,?)', [
            ('a',1,digest('original'),MARKER+'\n## A\n\n$x$', 'machine'),
            ('b',1,digest('old'),MARKER+'\n## B\n\n$x$', 'machine')])
    monkeypatch.setattr(scan,'renderer_sha256',lambda:'renderer')
    seen=[]
    def render(rows):
        seen.extend(rows)
        return {uid:{'rendered':1,'fallbacks':int(uid=='b'),'warning':False} for uid,_,_ in rows}
    monkeypatch.setattr(scan,'render_many',render)
    result=scan.scan(site,editorial,output,batch_size=1)
    assert result['examined']==2 and result['draft']==1 and result['raw']==1
    assert result['stale_draft']==1 and result['formula_flagged']==1
    assert seen[1]==('b',0,'changed')
    with sqlite3.connect(output) as db:
        assert db.execute('SELECT kind,revision,source_hash FROM card_draft_scan WHERE card_id=?',('b',)).fetchone()==('raw',0,digest('changed'))
    with pytest.raises(FileExistsError):
        scan.scan(site,editorial,output)
