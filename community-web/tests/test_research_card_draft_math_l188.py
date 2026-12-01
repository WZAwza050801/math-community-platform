import sqlite3

import pytest

from scripts import research_card_draft_math_l188 as math
from site_app.problem_editorial_store import MARKER, digest
from site_app.research_aux_math_l188 import renderer_sha256


def test_only_isolated_greek_commands_outside_math_are_wrapped():
    source=MARKER+'\n## Example\n\n'+r'For \psi, let $\psi>0$. Given \gamma(t) and \psi_1.'
    revised,added=math.delimit_isolated(source)
    assert revised==MARKER+'\n## Example\n\n'+r'For $\psi$, let $\psi>0$. Given $\gamma$(t) and \psi_1.'
    assert added==[r'\psi',r'\gamma']


def test_code_and_unbalanced_math_are_not_changed():
    for body in (r'Code `\psi`.',r'Broken $\psi and \gamma'):
        with pytest.raises(ValueError):math.delimit_isolated(MARKER+'\n## Title\n\n'+body)


def test_simple_topic_notation_is_exact_and_avoids_partial_expressions():
    text=MARKER+'\n## Topic\n\n'+r'The spaces R^n and T_2(p), with $x_1$ already formatted.'
    revised,added=math.delimit_topic_simple(text)
    assert revised==MARKER+'\n## Topic\n\n'+r'The spaces $R^n$ and $T_2(p)$, with $x_1$ already formatted.'
    assert added==['R^n','T_2(p)']
    for body in ['An expression x_1+y_1 is displayed.', 'Use a variable in f(x_1).',
                 'The angle is (a−z^2)^2.', 'There is a parameter abc_1.',
                 'Let S={x_1 in A} be a set.', 'Look at https://example.org/A_1.',
                 'The expression c r^α appears.', 'The cycle is sum_a m_a C_a.',
                 'The cohomology H^*(Y_x,F_ell) is considered.', 'The quantity epsilon T_f(r) is bounded.',
                 'The map e↦g_e is given.']:
        try:
            result, found = math.delimit_topic_simple(MARKER+'\n## Topic\n\n'+body)
            assert not found
        except ValueError:
            pass


def test_topic_profile_only_changes_matching_machine_topic_and_is_repeatable(tmp_path,monkeypatch):
    site,editorial,audit=(tmp_path/n for n in ('site.db','draft.db','audit.db'))
    source='The space R^n is considered.';old=MARKER+'\n## Topic\n\n'+source
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL)',('card',source))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',('card',1,digest(source),source,'Topic',old,'machine','{"kind":"l188_machine_topic_label_v1"}'))
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(math.SCAN_FORMAT,renderer_sha256()))
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT,source_hash TEXT,revision INTEGER,content_hash TEXT,
            kind TEXT,syntax_flag INTEGER,bare_macro_flag INTEGER,fallbacks INTEGER,warning INTEGER)''')
        db.execute('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?)',('card',digest(source),1,digest(old),'draft',0,0,0,0))
    monkeypatch.setattr(math,'backup',lambda *args:None)
    report=math.report_for(math._read(site,editorial,audit,profile='topic-simple'))
    assert report['format']==math.TOPIC_FORMAT and len(report['items'])==1
    assert math.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'backup')['applied']==1
    assert math.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'backup2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        first,second=db.execute('SELECT source_text,title,markdown FROM card_editorial_history ORDER BY revision').fetchall()
        assert first==(source,'Topic',old) and second[0:2]==(source,'Topic') and '$R^n$' in second[2]


def test_existing_machine_profile_preserves_source_title_body_and_history(tmp_path,monkeypatch):
    site,editorial,audit=(tmp_path/n for n in ('site.db','draft.db','audit.db'))
    source='The space R^n is considered.';old=MARKER+'\n## Subject\n\n'+source
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL)',('card',source))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',('card',1,digest(source),source,'Subject',old,'machine','{"kind":"l188_existing_machine_topic_label_v1"}'))
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(math.SCAN_FORMAT,renderer_sha256()))
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT,source_hash TEXT,revision INTEGER,content_hash TEXT,
            kind TEXT,syntax_flag INTEGER,bare_macro_flag INTEGER,fallbacks INTEGER,warning INTEGER)''')
        db.execute('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?)',('card',digest(source),1,digest(old),'draft',0,0,0,0))
    monkeypatch.setattr(math,'backup',lambda *args:None)
    report=math.report_for(math._read(site,editorial,audit,profile='existing-simple'))
    assert report['format']==math.EXISTING_FORMAT and len(report['items'])==1
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE card_editorial_history SET provenance=?', ('{"kind":"l188_raw_math_boundaries_v1"}',))
    with pytest.raises(ValueError):
        math.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'changed')
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE card_editorial_history SET provenance=?', ('{"kind":"l188_existing_machine_topic_label_v1"}',))
    assert math.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'backup')['applied']==1
    assert math.apply(report,site,editorial,audit,tmp_path/'m',tmp_path/'r',tmp_path/'backup2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        first,second=db.execute('SELECT source_text,title,markdown,provenance FROM card_editorial_history ORDER BY revision').fetchall()
    assert first[2]==old and second[:2]==(source,'Subject')
    assert second[2].replace('$','')==old and 'l188_existing_machine_topic_label_v1' in second[3]


def test_existing_machine_profile_will_not_use_missing_source_expression(tmp_path):
    # The source does not contain the machine draft's symbol; do not promote it.
    site,editorial,audit=(tmp_path/n for n in ('site.db','draft.db','audit.db'))
    source='A different notation is considered.';old=MARKER+'\n## Subject\n\nThe space R^n is considered.'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL)',('card',source))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',('card',1,digest(source),source,'Subject',old,'machine','{"kind":"l188_raw_math_boundaries_v1"}'))
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(math.SCAN_FORMAT,renderer_sha256()))
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT,source_hash TEXT,revision INTEGER,content_hash TEXT,
            kind TEXT,syntax_flag INTEGER,bare_macro_flag INTEGER,fallbacks INTEGER,warning INTEGER)''')
        db.execute('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?)',('card',digest(source),1,digest(old),'draft',0,0,0,0))
    assert not math.report_for(math._read(site,editorial,audit,profile='existing-simple'))['items']


def test_batch_binds_draft_and_keeps_history(tmp_path,monkeypatch):
    site,editorial,audit=(tmp_path/n for n in ('site.db','draft.db','audit.db'))
    source=r'For \psi, let $x>0$.'
    old=MARKER+'\n## Title\n\n'+source
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL)',('card',source))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',('card',1,digest(source),source,'Title',old,'machine','{}'))
    with sqlite3.connect(audit) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)',(math.SCAN_FORMAT,renderer_sha256()))
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT,source_hash TEXT,revision INTEGER,content_hash TEXT,
            kind TEXT,syntax_flag INTEGER,bare_macro_flag INTEGER,fallbacks INTEGER,warning INTEGER)''')
        db.execute('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?)',('card',digest(source),1,digest(old),'draft',0,1,0,0))
    backups=[];monkeypatch.setattr(math,'backup',lambda *args:backups.append(args))
    report=math.report_for(math._read(site,editorial,audit))
    assert len(report['items'])==1 and report['items'][0]['edits']==1
    assert math.apply(report,site,editorial,audit,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['applied']==1
    assert math.apply(report,site,editorial,audit,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['already_applied']==1
    assert len(backups)==1
    with sqlite3.connect(editorial) as db:
        oldrow,newrow=db.execute('SELECT source_text,markdown FROM card_editorial_history ORDER BY revision').fetchall()
        assert oldrow==(source,old) and newrow[0]==source and r'$\psi$' in newrow[1]
    with sqlite3.connect(site) as db:db.execute('UPDATE research_cards SET statement=?',('changed',))
    with pytest.raises(ValueError):math.apply(report,site,editorial,audit,tmp_path/'meta',tmp_path/'review',tmp_path/'backup2')
