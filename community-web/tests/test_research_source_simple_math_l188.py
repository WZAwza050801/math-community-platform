import json
import sqlite3

import pytest

from scripts import research_source_simple_math_l188 as worker
from site_app.problem_editorial_store import MARKER,digest
from site_app.research_aux_math_l188 import renderer_sha256
from test_research_source_paragraphs_l188 import source_draft
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture
def simple(source_draft,tmp_path):
    site,editorial,_,_=source_draft
    source='Consider x_i here. Within {z_1} keep the raw notation. The existing value y^2 is already given.'
    draft=MARKER+'\n## Machine topic\n\n'+source.replace('y^2','$y^2$')
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),draft))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),draft))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    audit=tmp_path/'audit.db'
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(worker.SCAN_FORMAT,renderer_sha256()))
        db.execute('CREATE TABLE body_math_scan(uid TEXT,revision INTEGER,source_hash TEXT,draft_sha256 TEXT,fallbacks INTEGER,warning INTEGER)')
        db.execute('INSERT INTO body_math_scan VALUES(?,?,?,?,0,0)',('p1',1,digest(source),digest(draft)))
    with sqlite3.connect(tmp_path/'r') as db:
        db.execute('CREATE TABLE research_reviews(uid TEXT)')
    return site,editorial,audit,source,draft


def test_isolated_notation_preserves_source_existing_math_and_notes(simple,tmp_path,monkeypatch):
    site,editorial,audit,source,draft=simple
    report=worker.preview(site,editorial,audit)
    assert len(report['items'])==1 and report['items'][0]['expressions']==1
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        current=db.execute('SELECT markdown,revision,provenance FROM editorial').fetchone()
        assert '$x_i$' in current[0] and '$y^2$' in current[0] and '{z_1}' in current[0]
        assert current[0].split('\n\n',1)[1].replace('$','')==source
        assert current[1]==2 and json.loads(current[2])['title_origin']=='machine'
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_ambiguous_contexts_and_braces_are_skipped():
    draft=MARKER+'\n## Topic\n\nFor x_i = y and {z_1} retain notation. Consider p_j here.'
    new,added=worker.delimit(draft)
    assert added==['p_j'] and '$p_j$' in new and 'x_i = y' in new and '{z_1}' in new
    with pytest.raises(ValueError):worker.delimit(MARKER+'\n## Topic\n\nVisit https://example.test/x_i here.')


def test_parenthesized_isolated_notation_and_ambiguous_expressions():
    draft=MARKER+'\n## Topic\n\nTake (C^n, 0), (X, F_q), and ($y_1$, z_2). Keep (x_i + 1, 0), {a_1}, and (x_12, 0).'
    new,added=worker.delimit_parenthesized(draft)
    assert added==['C^n','F_q','z_2']
    assert '($C^n$, 0), (X, $F_q$), and ($y_1$, $z_2$)' in new
    assert '(x_i + 1, 0), {a_1}, and (x_12, 0)' in new
    with pytest.raises(ValueError):worker.delimit_parenthesized(MARKER+'\n## Topic\n\nBroken (x_i, 0].')
    with pytest.raises(ValueError):worker.delimit_parenthesized(MARKER+'\n## Topic\n\nVisit https://example.test/(x_i,0).')


def test_parenthesized_profile_is_source_exact_and_replayable(simple,tmp_path,monkeypatch):
    site,editorial,audit,_,_=simple
    source='Consider (C^n, 0) and (X, F_q).'
    draft=MARKER+'\n## Machine topic\n\n'+source
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),draft))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),draft))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    with sqlite3.connect(audit) as db:db.execute('UPDATE body_math_scan SET source_hash=?,draft_sha256=?',(digest(source),digest(draft)))
    report=worker.preview(site,editorial,audit,reviews=tmp_path/'r',profile='simple-paren')
    assert len(report['items'])==1 and report['items'][0]['expressions']==2
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        new,provenance=db.execute('SELECT markdown,provenance FROM editorial').fetchone()
        assert new.split('\n\n',1)[1].replace('$','')==source
        assert json.loads(provenance)['notation_repair']==worker.PAREN_REPAIR


def test_manual_history_or_source_change_blocks_apply(simple,tmp_path):
    site,editorial,audit,source,_=simple
    report=worker.preview(site,editorial,audit)
    with sqlite3.connect(editorial) as db:db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
    with pytest.raises(ValueError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')


def test_existing_or_late_human_review_blocks_simple_math(simple,tmp_path,monkeypatch):
    site,editorial,audit,_,_=simple
    report=worker.preview(site,editorial,audit,reviews=tmp_path/'r')
    with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    with pytest.raises(ValueError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(tmp_path/'r') as db:db.execute('DELETE FROM research_reviews')
    def add_review(*args):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT revision FROM editorial').fetchone()==(1,)


def test_source_relation_profile_preserves_existing_math(simple,tmp_path,monkeypatch):
    site,editorial,audit,_,_=simple
    source='For n = 2 and ε > 0, let u = F on Y. Existing p=1 stays.'
    draft=MARKER+'\n## Machine topic\n\n'+source.replace('p=1','$p=1$')
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),draft))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),draft))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    with sqlite3.connect(audit) as db:db.execute('UPDATE body_math_scan SET source_hash=?,draft_sha256=?',(digest(source),digest(draft)))
    report=worker.preview(site,editorial,audit,reviews=tmp_path/'r',profile='relation')
    assert len(report['items'])==1 and report['items'][0]['expressions']==3
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        new,provenance=db.execute('SELECT markdown,provenance FROM editorial').fetchone()
        assert '$n = 2$' in new and '$ε > 0$' in new and '$u = F$' in new and '$p=1$' in new
        assert new.split('\n\n',1)[1].replace('$','')==source
        assert json.loads(provenance)['notation_repair']==worker.RELATION_REPAIR


def test_scripted_relation_profile_is_independent_and_replayable(simple,tmp_path,monkeypatch):
    site,editorial,audit,_,_=simple
    source='Let k = F_q be a field. Then z_1 = 0 and n ≥ 2.'
    draft=MARKER+'\n## Machine topic\n\n'+source
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?',(digest(source),digest(source),draft))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?',(digest(source),draft))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    with sqlite3.connect(audit) as db:db.execute('UPDATE body_math_scan SET source_hash=?,draft_sha256=?',(digest(source),digest(draft)))
    report=worker.preview(site,editorial,audit,reviews=tmp_path/'r',profile='relation-scripted')
    assert len(report['items'])==1 and report['items'][0]['expressions']==2
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        new,provenance=db.execute('SELECT markdown,provenance FROM editorial').fetchone()
        assert '$k = F_q$' in new and '$z_1 = 0$' in new and '$n ≥ 2$' not in new
        assert new.split('\n\n',1)[1].replace('$','')==source
        assert json.loads(provenance)['notation_repair']==worker.SCRIPTED_RELATION_REPAIR


def test_failed_history_write_rolls_back(simple,tmp_path,monkeypatch):
    site,editorial,audit,_,draft=simple
    report=worker.preview(site,editorial,audit)
    with sqlite3.connect(editorial) as db:db.execute("CREATE TRIGGER abort_history BEFORE INSERT ON editorial_history BEGIN SELECT RAISE(ABORT,'failure'); END")
    monkeypatch.setattr(worker,'backup',lambda *args:None)
    with pytest.raises(sqlite3.IntegrityError):worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')
    with sqlite3.connect(editorial) as db:assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)


@pytest.mark.parametrize('kind',[worker.BASE_KIND,worker.BASE_PARAGRAPH_KIND])
def test_baseline_keeps_its_unformatted_status_after_simple_math(simple,tmp_path,monkeypatch,kind):
    site,editorial,audit,_,_=simple;provenance=json.dumps({'kind':kind,'title_origin':'machine'})
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET provenance=?',(provenance,))
        db.execute('UPDATE editorial_history SET provenance=?',(provenance,))
    report=worker.preview(site,editorial,audit);monkeypatch.setattr(worker,'backup',lambda *args:None)
    assert worker.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
    with sqlite3.connect(editorial) as db:assert json.loads(db.execute('SELECT provenance FROM editorial').fetchone()[0])['kind']==kind
