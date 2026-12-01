import hashlib
import json
import sqlite3

import pytest

from scripts.research_card_math_scan_l188 import scan
from scripts.research_card_external_titles_l188 import apply, plan, report_for
from site_app.research_card_editorial_l188 import initialize, save_card_draft, read_card_draft
from site_app.problem_editorial_store import digest, MARKER, initialize as initialize_editorial


DATASET = 'unsolvedmath_hf:cafsdf/UnsolvedMath@2026-06-25'
URL = 'https://huggingface.co/datasets/cafsdf/UnsolvedMath'


def fixture(tmp_path):
    site, editorial, audit, upstream = [tmp_path / x for x in ('site.sqlite', 'editorial.sqlite', 'audit.sqlite', 'upstream.json')]
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,source_url TEXT,source_dataset TEXT,source_id TEXT,label TEXT,paper_status TEXT)')
        rows = [
            ('a', None, r'Alpha. Is $x>0$?', URL, DATASET, 'UM-1', 'open_problem', 'external_open'),
            ('b', None, r'Beta. Let $y>0$', URL, DATASET, 'UM-2', 'open_problem', 'external_open'),
            ('c', None, r'Gamma. Is $\badmacro{x}$?', URL, DATASET, 'UM-3', 'open_problem', 'external_open'),
            ('d', None, 'Delta. Changed claim.', URL, DATASET, 'UM-4', 'open_problem', 'external_open'),
            ('e', None, r'Epsilon. Is $z>0$?', URL, DATASET, 'UM-5', 'open_problem', 'external_open'),
            ('f', None, r'Zeta. Is $ \lim x=1? $', URL, DATASET, 'UM-6', 'open_problem', 'external_open'),
        ]
        db.executemany('INSERT INTO research_cards VALUES(?,?,?,?,?,?,?,?)', rows)
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT PRIMARY KEY)')
        db.execute('CREATE TABLE editorial_history(uid TEXT,revision INTEGER)')
    initialize(editorial)
    upstream.write_text(json.dumps([
        {'id': 1, 'title': 'Alpha', 'statement': r'Is $x>0$?'},
        {'id': 2, 'title': 'Beta', 'statement': r'Let $y>0$.'},
        {'id': 3, 'title': 'Gamma', 'statement': r'Is $\badmacro{x}$?'},
        {'id': 4, 'title': 'Delta', 'statement': 'Original claim.'},
        {'id': 5, 'title': 'Epsilon', 'statement': r'Is $z>0$?'},
        {'id': 6, 'title': 'Zeta', 'statement': r'Is $ \lim x=1? $'},
    ]), encoding='utf-8')
    scan(site, audit)
    save_card_draft(site, editorial, 'e', digest(r'Epsilon. Is $z>0$?'), 'Existing',
                    MARKER + '\n## Existing\n\nOriginal', 'manual', 'already reviewed for layout', 0)
    sha = hashlib.sha256(upstream.read_bytes()).hexdigest()
    return site, editorial, audit, upstream, sha


def test_titles_are_bound_to_upstream_raw_source_and_renderer(tmp_path):
    args = fixture(tmp_path)
    result = plan(*args)
    assert [x['card_id'] for x in result['candidates']] == ['a', 'b']
    assert result['skipped']['formula_warning'] == 1
    assert result['skipped']['upstream_body_mismatch'] == 1
    assert result['skipped']['existing_draft'] == 1
    assert result['skipped']['spaced_math_candidate'] == 1
    for item in result['candidates']:
        assert item['title'] + '. ' + item['body'] == item['source']
        assert item['markdown'].startswith(MARKER + '\n## ' + item['title'] + '\n\n')
    report = report_for(result)
    assert 'source' not in report['candidates'][0] and 'markdown' not in report['candidates'][0]
    with pytest.raises(ValueError, match='[Uu]pstream'):
        plan(*args[:-1], '0' * 64)
    with sqlite3.connect(args[2]) as db:
        db.execute("UPDATE scan_manifest SET renderer_sha256='old'")
    with pytest.raises(ValueError, match='renderer'):
        plan(*args)


def test_source_change_does_not_create_draft(tmp_path):
    args = fixture(tmp_path)
    with sqlite3.connect(args[0]) as db:
        db.execute("UPDATE research_cards SET statement='Alpha. changed' WHERE id='a'")
    result = plan(*args)
    assert [x['card_id'] for x in result['candidates']] == ['b']
    assert result['skipped']['source_mismatch'] == 1
    with sqlite3.connect(args[1]) as db:
        assert db.execute('SELECT count(*) FROM card_editorial_history').fetchone()[0] == 1


def test_apply_backups_transaction_and_safe_replay(tmp_path):
    from test_research_metadata_l188 import make_snapshot
    from site_app.internal_archive_builder import build
    from site_app.research_backup_l188 import verify
    from site_app.research_metadata_l188 import project
    from site_app.research_review_l188 import initialize as initialize_reviews

    source, site, editorial, audit, upstream, metadata, reviews = [tmp_path/x for x in
        ('source.sqlite','site.sqlite','editorial.sqlite','audit.sqlite','upstream.json','metadata.sqlite','reviews.sqlite')]
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict); CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);''')
        for uid, sid, statement in [('a','UM-1',r'Alpha. Is $x>0$?'), ('b','UM-2',r'Beta. Let $y>0$')]:
            db.execute('INSERT INTO problems(id,canonical_uid,self_contained,label,paper_time_status) VALUES(?,NULL,?,?,?)',
                       (uid,statement,'open_problem','external_open'))
            db.execute('INSERT INTO external_card_meta(card_id,source_dataset,source_id,source_url,license) VALUES(?,?,?,?,?)',
                       (uid,DATASET,sid,URL,'CC BY 4.0'))
    build(source, site); project(source, metadata); initialize_editorial(site, editorial)
    initialize(editorial); initialize_reviews(reviews); scan(site, audit)
    upstream.write_text(json.dumps([{'id':1,'title':'Alpha','statement':r'Is $x>0$?'},
                                    {'id':2,'title':'Beta','statement':r'Let $y>0$.'}]), encoding='utf-8')
    sha = hashlib.sha256(upstream.read_bytes()).hexdigest()
    report = report_for(plan(site,editorial,audit,upstream,sha))
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER fail_second BEFORE INSERT ON card_editorial_history WHEN NEW.card_id='b' BEGIN SELECT RAISE(ABORT,'injected failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        apply(report,site,editorial,audit,upstream,metadata,reviews,tmp_path/'failed-backup')
    assert read_card_draft(editorial,'a',r'Alpha. Is $x>0$?') is None
    assert not site.with_name('.'+site.name+'.l188-refresh.lock').exists()
    with sqlite3.connect(editorial) as db:db.execute('DROP TRIGGER fail_second')
    result = apply(report,site,editorial,audit,upstream,metadata,reviews,tmp_path/'before')
    assert result['inserted'] == 2 and result['already_applied'] == 0
    verify(tmp_path/'before')
    assert read_card_draft(editorial,'a',r'Alpha. Is $x>0$?')['origin'] == 'machine'
    replay = apply(report,site,editorial,audit,upstream,metadata,reviews,tmp_path/'before-replay')
    assert replay['inserted'] == 0 and replay['already_applied'] == 2
    with sqlite3.connect(site) as db:db.execute("UPDATE research_cards SET statement='Alpha. changed' WHERE id='a'")
    with pytest.raises(ValueError, match='report'):
        apply(report,site,editorial,audit,upstream,metadata,reviews,tmp_path/'changed')
    assert not (tmp_path/'changed').exists()
