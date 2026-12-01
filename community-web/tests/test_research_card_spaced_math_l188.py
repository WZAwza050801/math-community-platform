import hashlib
import json
import sqlite3

import pytest

from scripts.research_card_math_scan_l188 import scan
from scripts.research_card_spaced_math_l188 import normalize, plan, report_for
from site_app.problem_editorial_store import digest, MARKER
from site_app.research_card_editorial_l188 import initialize, save_card_draft

DATASET = 'unsolvedmath_hf:cafsdf/UnsolvedMath@2026-06-25'
URL = 'https://huggingface.co/datasets/cafsdf/UnsolvedMath'


def test_normalize_only_paired_math_boundary_spaces_and_record_edits():
    original = r'Given $x>0$, is $ \lim_{n\to\infty} x_n = 0 $?'
    revised, formulas, edits = normalize(original)
    assert revised == r'Given $x>0$, is $\lim_{n\to\infty} x_n = 0$?'
    assert formulas == ['x>0', r'\lim_{n\to\infty} x_n = 0']
    assert len(edits) == 1 and edits[0]['leading'] == edits[0]['trailing'] == 1
    entry = edits[0]
    assert original[entry['start']:entry['end']].strip(' ') == formulas[1]


def test_notation_profile_accepts_explicit_math_but_rejects_ambiguous_currency():
    original = r'Let $ p_n(z)=\prod_{i\leq n}(z-z_i). $ and $ a_1<a_2<\cdots $.'
    revised, formulas, edits = normalize(original, profile='notation')
    assert revised == r'Let $p_n(z)=\prod_{i\leq n}(z-z_i).$ and $a_1<a_2<\cdots$.'
    assert len(edits) == 2
    assert formulas == [r'p_n(z)=\prod_{i\leq n}(z-z_i).', r'a_1<a_2<\cdots']
    for text in [r'Price $ 100 $.', r'Ambiguous $ x + y $.', r'Broken $ x=1 $ and $ y=2',
                 'Corrupt $x\not\\equiv y$ and $ n=2 $.']:
        with pytest.raises(ValueError):
            normalize(text, profile='notation')


@pytest.mark.parametrize('text', [
    r'Price $3000; is $ \lim x $? ',
    r'Unmatched $ \lim x',
    r'Ambiguous $ x + y $',
    r'Code `$ \lim x $`',
    r'Display $$x$$ and $ \lim x $',
    r'Mixed \(x\) and $ \lim x $',
    'Multiline $ \\lim x\n y $',
    r'Bare \unknown and $ \lim x $',
])
def test_ambiguous_or_unsafe_input_is_rejected(text):
    with pytest.raises(ValueError):
        normalize(text)


def test_plan_is_source_bound_and_does_not_override_existing(tmp_path):
    site, editorial, audit, upstream = [tmp_path / x for x in ('site.sqlite','editorial.sqlite','audit.sqlite','upstream.json')]
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,source_url TEXT,source_dataset TEXT,source_id TEXT,label TEXT,paper_status TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,?,?,?,?,?,?)', [
            ('a',None,r'Alpha. Is $ \lim x=0? $',URL,DATASET,'UM-1','open_problem','external_open'),
            ('b',None,r'Beta. Is $ \unknown{x} $? ',URL,DATASET,'UM-2','open_problem','external_open'),
            ('c',None,r'Gamma. Is $ \lim y=0? $',URL,DATASET,'UM-3','open_problem','external_open'),
            ('d',None,r'Delta. Does $ p_n(z)=z_1 $ hold?',URL,DATASET,'UM-4','open_problem','external_open'),
        ])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT PRIMARY KEY)')
        db.execute('CREATE TABLE editorial_history(uid TEXT,revision INTEGER)')
    initialize(editorial);scan(site,audit)
    save_card_draft(site,editorial,'c',digest(r'Gamma. Is $ \lim y=0? $'),'Manual',
                    MARKER+'\n## Manual\n\nOriginal','manual','human layout',0)
    upstream.write_text(json.dumps([
        {'id':1,'title':'Alpha','statement':r'Is $ \lim x=0? $'},
        {'id':2,'title':'Beta','statement':r'Is $ \unknown{x} $? '},
        {'id':3,'title':'Gamma','statement':r'Is $ \lim y=0? $'},
        {'id':4,'title':'Delta','statement':r'Does $ p_n(z)=z_1 $ hold?'},
    ]),encoding='utf-8')
    sha=hashlib.sha256(upstream.read_bytes()).hexdigest()
    result=plan(site,editorial,audit,upstream,sha)
    assert [x['card_id'] for x in result['candidates']]==['a']
    assert result['skipped']['render_unresolved']==1 and result['skipped']['existing_draft']==1
    item=result['candidates'][0]
    assert item['source']==r'Alpha. Is $ \lim x=0? $'
    assert r'$\lim x=0?$' in item['markdown']
    assert 'source' not in report_for(result)['candidates'][0]
    expanded=plan(site,editorial,audit,upstream,sha,profile='notation')
    assert [x['card_id'] for x in expanded['candidates']]==['a','d']
    assert r'$p_n(z)=z_1$' in expanded['candidates'][1]['markdown']
    with sqlite3.connect(site) as db:db.execute("UPDATE research_cards SET statement='Alpha. changed' WHERE id='a'")
    assert not plan(site,editorial,audit,upstream,sha)['candidates']
