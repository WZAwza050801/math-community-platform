import hashlib
import json
import sqlite3

import pytest

from scripts import research_card_existing_spacing_l188 as spacing
from site_app.problem_editorial_store import MARKER, digest


def test_removes_only_space_inside_paired_math():
    body=r'If $x>0$ then $ N \gg 2^{n}. $'
    revised,added,count=spacing.normalize_body(body)
    assert revised==r'If $x>0$ then $N \gg 2^{n}.$'
    assert added==[r'N \gg 2^{n}.'] and count==1


@pytest.mark.parametrize('body', [r'A $ longer sentence $ here.',r'Unclosed $ x>0',r'Mixed $$x$$ and $ y>0 $',r'Code `$ x>0 $`'])
def test_ambiguous_spaced_content_is_left_unmodified(body):
    with pytest.raises(ValueError):spacing.normalize_body(body)


def test_upstream_and_revision_are_bound_and_replay_is_safe(tmp_path,monkeypatch):
    site,editorial,upstream=(tmp_path/n for n in ('site.db','draft.db','upstream.json'))
    title='Problem';body=r'Is $ N \gg 2^n $?';source=title+'. '+body
    markdown=MARKER+'\n## '+title+'\n\n'+body+'\n'
    raw=json.dumps([{'id':1,'title':title,'statement':body}]).encode()
    upstream.write_bytes(raw);sha=hashlib.sha256(raw).hexdigest()
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,source_id TEXT,source_url TEXT,label TEXT,paper_status TEXT,canonical_uid TEXT,source_dataset TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,?,?,?,?,?,?)',('card',source,'UM-1',spacing.URL,'open_problem','external_open',None,spacing.DATASET))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT)')
        db.execute('INSERT INTO card_editorial_history VALUES(?,?,?,?,?,?,?,?)',('card',1,digest(source),source,title,markdown,'machine',json.dumps({'kind':spacing.TITLE_KIND})))
    backups=[];monkeypatch.setattr(spacing,'backup',lambda *args:backups.append(args))
    report=spacing.report_for(spacing._read(site,editorial,upstream,sha))
    assert len(report['items'])==1 and report['items'][0]['edits']==1
    assert spacing.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['applied']==1
    assert spacing.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'backup')['already_applied']==1
    assert len(backups)==1
    with sqlite3.connect(editorial) as db:
        rows=db.execute('SELECT revision,source_text,markdown FROM card_editorial_history ORDER BY revision').fetchall()
        assert rows[0]==(1,source,markdown) and rows[1][1]==source and '$N \\gg 2^n$' in rows[1][2]
    upstream.write_bytes(b'changed')
    with pytest.raises(ValueError):spacing.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'new-backup')
    upstream.write_bytes(raw)
    with sqlite3.connect(site) as db:db.execute('UPDATE research_cards SET statement=?',('changed',))
    with pytest.raises(ValueError):spacing.apply(report,site,editorial,upstream,sha,tmp_path/'meta',tmp_path/'review',tmp_path/'new-backup')
