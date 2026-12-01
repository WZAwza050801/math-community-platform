import sqlite3
import pytest

from scripts import research_card_parts_l188 as parts
from scripts.research_card_parts_l188 import separate_parts
from site_app.problem_editorial_store import MARKER, digest


def test_only_newlines_before_explicit_sequential_parts_change():
    before=MARKER+'\n## Example\n\nIntro $x$.\n(a) First $x^2$.\n(b) Next.\n(c) Last.'
    after=separate_parts(before)
    assert after==MARKER+'\n## Example\n\nIntro $x$.\n\n(a) First $x^2$.\n\n(b) Next.\n\n(c) Last.'
    assert separate_parts(after)==after


def test_nonsequential_labels_are_not_guessed():
    text=MARKER+'\n## Example\n\nStart.\n(a) One.\n(c) Three.'
    assert separate_parts(text)==text


def test_labels_inside_display_formula_are_rejected():
    text=MARKER+'\n## Example\n\n$$\n(a) x\n(b) y\n$$'
    with pytest.raises(ValueError):
        separate_parts(text)


def test_batch_preserves_history_skips_manual_and_is_idempotent(tmp_path,monkeypatch):
    site,editorial=(tmp_path/name for name in ('site.db','draft.db'))
    source='Original source'
    markdown=MARKER+'\n## Title\n\nIntro.\n(a) One.\n(b) Two.'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,NULL)',[('a',source),('b',source)])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.executemany('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',[
            ('a',1,digest(source),source,'Title',markdown,'machine','{}'),
            ('b',1,digest(source),source,'Title',markdown,'manual','{}')])
    monkeypatch.setattr(parts,'renderer_sha256',lambda:'renderer')
    monkeypatch.setattr(parts,'render_many',lambda rows:{uid:{'fallbacks':0,'warning':False,'rendered':0,'observed_formulas':[]} for uid,_,_ in rows})
    backups=[]
    monkeypatch.setattr(parts,'backup',lambda *args:backups.append(args))
    report=parts.preview(site,editorial)
    assert [x['uid'] for x in report['items']]==['a']
    assert parts.apply(report,site,editorial,tmp_path/'meta',tmp_path/'reviews',tmp_path/'backup')['applied']==1
    assert parts.apply(report,site,editorial,tmp_path/'meta',tmp_path/'reviews',tmp_path/'backup')['already_applied']==1
    assert len(backups)==1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM card_editorial_history WHERE card_id=? ORDER BY revision',('a',)).fetchall()==[(1,markdown),(2,separate_parts(markdown))]
        assert db.execute('SELECT count(*) FROM card_editorial_history WHERE card_id=?',('b',)).fetchone()[0]==1
