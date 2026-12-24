import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from scripts.campus_trial_build import build
from scripts.campus_trial_select import SCAN_FORMAT, select
from site_app.db import init_db
from site_app.research_aux_math_l188 import renderer_sha256


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def sample_inputs(tmp_path):
    index, editorial, audit = (tmp_path / name for name in ('index.db', 'editorial.db', 'audit.db'))
    init_db(index)
    text = 'Original statement'
    draft = '### 陈述\n' + '数学内容' * 12 + '\n### 背景\n说明。'
    with closing(sqlite3.connect(index)) as db, db:
        db.executescript('''
          CREATE TABLE research_meta(uid TEXT PRIMARY KEY,review_state TEXT);
          CREATE TABLE research_cards(id TEXT,canonical_uid TEXT);
          CREATE TABLE research_events(uid TEXT);
          CREATE TABLE research_suggestions(card_id TEXT,canonical_uid TEXT);
          CREATE TABLE research_macro_candidates(uid TEXT);
        ''')
        for uid in ('a', 'b'):
            db.execute("INSERT INTO problems VALUES (?,?,?,'','pending_verification','overall',NULL,'[]')", (uid, uid, text))
            db.execute("INSERT INTO research_meta VALUES (?,'draft')", (uid,))
            db.execute('INSERT INTO sources VALUES (?,?,?,?,?)', (uid, uid, 'source', '', 'https://example.invalid/' + uid))
            db.execute('INSERT INTO research_cards VALUES (?,?)', ('card-' + uid, uid))
        db.execute("INSERT INTO users(forum_user_id,handle,email,password_hash,nickname) VALUES('secret','secret','x@example.invalid','x','Secret')")
    with closing(sqlite3.connect(editorial)) as db, db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT,revision INTEGER,in_source INTEGER);
          CREATE TABLE editorial_history(uid TEXT,notes TEXT);
          CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,verdict TEXT);
          CREATE TABLE editorial_source_findings(uid TEXT,summary TEXT);
          CREATE TABLE editorial_source_macro(uid TEXT,definition TEXT);''')
        for uid in ('a', 'b'):
            db.execute('INSERT INTO editorial VALUES (?,?,?,?,?,?,?,?,?)', (uid, digest(text), digest(text), '标题', draft, 'pending_review', '', 1, 1))
            db.execute('INSERT INTO editorial_history VALUES (?,?)', (uid, 'history-' + uid))
    with closing(sqlite3.connect(audit)) as db, db:
        db.executescript('''CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT);
          CREATE TABLE hint_scan_manifest(format TEXT);
          CREATE TABLE body_math_scan(uid TEXT,source_hash TEXT,draft_sha256 TEXT,revision INTEGER,fallbacks INTEGER,warning INTEGER);
          CREATE TABLE body_math_hints(uid TEXT);''')
        db.execute('INSERT INTO scan_manifest VALUES (?,?)', (SCAN_FORMAT, renderer_sha256()))
        for uid in ('a', 'b'):
            db.execute('INSERT INTO body_math_scan VALUES (?,?,?,?,0,0)', (uid, digest(text), digest(draft), 1))
            db.execute('INSERT INTO body_math_hints VALUES (?)', (uid,))
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps(select(index, editorial, audit, 1)), encoding='utf-8')
    return index, editorial, audit, manifest


def test_build_contains_only_selected_records_and_no_source_users(tmp_path):
    inputs = sample_inputs(tmp_path)
    out = tmp_path / 'isolated'
    assert build(*inputs, out)['count'] == 1
    with closing(sqlite3.connect(out / 'index.sqlite')) as db:
        assert db.execute('SELECT problem_uid FROM problems').fetchall() == [('a',)]
        assert db.execute('SELECT id FROM research_cards').fetchall() == [('card-a',)]
        assert db.execute('SELECT count(*) FROM users').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM sessions').fetchone()[0] == 0
    for name, table in (('editorial.sqlite', 'editorial_history'), ('audit.sqlite', 'body_math_scan')):
        with closing(sqlite3.connect(out / name)) as db:
            assert db.execute(f'SELECT uid FROM {table}').fetchall() == [('a',)]


def test_refuses_stale_manifest_and_existing_output(tmp_path):
    inputs = sample_inputs(tmp_path)
    out = tmp_path / 'isolated'
    build(*inputs, out)
    with pytest.raises(FileExistsError):
        build(*inputs, out)
    with closing(sqlite3.connect(inputs[1])) as db, db:
        db.execute("UPDATE editorial SET title='changed' WHERE uid='a'")
    with pytest.raises(ValueError, match='manifest does not match'):
        build(*inputs, tmp_path / 'stale')
    assert not (tmp_path / 'stale').exists()
