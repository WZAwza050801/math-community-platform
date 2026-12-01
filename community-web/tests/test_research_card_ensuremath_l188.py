import hashlib
import json
import sqlite3

import pytest

from scripts import research_card_ensuremath_l188 as ensure
from site_app.problem_editorial_store import digest


def test_only_standard_nested_operator_form_in_math_is_simplified():
    before=r'Value $x^{\mathsf{\ensuremath{\operatorname{RLD}}}}$.'
    after,count=ensure.normalize(before)
    assert after==r'Value $x^{\mathsf{{\operatorname{RLD}}}}$.' and count==1


@pytest.mark.parametrize('source',[
    r'Outside \ensuremath{\operatorname{RLD}}.',
    r'$x+\ensuremath{\alpha}$',
    r'$\text{\ensuremath{\operatorname{RLD}}}$',
    r'$\operatorname{\ensuremath{\operatorname{RLD}}}$',
])
def test_uncertain_or_text_mode_context_is_rejected(source):
    with pytest.raises(ValueError):ensure.normalize(source)


def test_import_is_source_bound_and_idempotent(tmp_path,monkeypatch):
    site,editorial,upstream=(tmp_path/n for n in ('site.db','draft.db','upstream.json'))
    title='Test problem';body=r'Consider $x^{\mathsf{\ensuremath{\operatorname{RLD}}}}$.'
    source=title+'. '+body
    raw=json.dumps([{'id':1,'title':title,'statement':body}]).encode();upstream.write_bytes(raw)
    sha=hashlib.sha256(raw).hexdigest()
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,source_id TEXT,source_url TEXT,label TEXT,paper_status TEXT,canonical_uid TEXT,source_dataset TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,?,?,?,?,?,?)',('card',source,'UM-1',ensure.URL,'open_problem','external_open',None,ensure.DATASET))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
    backups=[];monkeypatch.setattr(ensure,'backup',lambda *args:backups.append(args))
    report=ensure.report_for(ensure._read(site,editorial,upstream,sha))
    assert len(report['items'])==1 and report['items'][0]['before_fallbacks']==1
    assert ensure.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['applied']==1
    assert ensure.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['already_applied']==1
    assert len(backups)==1
    with sqlite3.connect(editorial) as db:
        source_text,markdown=db.execute('SELECT source_text,markdown FROM card_editorial_history').fetchone()
        assert source_text==source and r'\ensuremath' not in markdown and r'\operatorname{RLD}' in markdown
    upstream.write_bytes(b'changed')
    with pytest.raises(ValueError):ensure.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'next')
