"""S02: an approved S01 UID set bounds every isolated catalog store."""
import csv
import importlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from scripts.campus_trial_select import sha256_file
from site_app.campus_trial_access import validate
from site_app.trial_editions import content_digest
from test_campus_trial_build import digest, sample_inputs


UIDS = ('a', 'b', 'r', 'x')


def _source_inputs(tmp_path):
    index, editorial, audit, _ = sample_inputs(tmp_path)
    draft = '### 陈述\n' + '数学内容' * 12 + '\n### 背景\n说明。'
    with closing(sqlite3.connect(index)) as db, db:
        db.executescript("""
            ALTER TABLE research_meta ADD COLUMN rep_card TEXT;
            ALTER TABLE research_cards ADD COLUMN statement TEXT;
            ALTER TABLE research_cards ADD COLUMN source_title TEXT;
            ALTER TABLE research_cards ADD COLUMN source_url TEXT;
            ALTER TABLE research_cards ADD COLUMN source_year TEXT;
        """)
        for uid in ('r', 'x'):
            db.execute("INSERT INTO problems VALUES (?,?,?,'','pending_verification','overall',NULL,'[]')",
                       (uid, uid, 'Original statement ' + uid))
            db.execute("INSERT INTO research_meta(uid,review_state,rep_card) VALUES (?,?,?)",
                       (uid, 'blocked' if uid == 'r' else 'draft', 'card-' + uid))
            db.execute('INSERT INTO sources VALUES (?,?,?,?,?)',
                       ('source-' + uid, uid, 'source', '', 'https://example.invalid/' + uid))
            db.execute('INSERT INTO research_cards VALUES (?,?,?,?,?,?)',
                       ('card-' + uid, uid, 'Original statement ' + uid, 'Paper ' + uid, None, '2020'))
        for uid in UIDS:
            statement = 'Original statement ' + uid
            db.execute("UPDATE problems SET statement=? WHERE problem_uid=?", (statement, uid))
            db.execute("UPDATE research_meta SET rep_card=? WHERE uid=?", ('card-' + uid, uid))
            db.execute("""UPDATE research_cards SET statement=?,source_title=?,source_year='2020'
                          WHERE canonical_uid=?""", (statement, 'Paper ' + uid, uid))
            db.execute('INSERT INTO problem_aliases VALUES (?,?)', ('old-' + uid, uid))
            db.execute('INSERT INTO cards VALUES (?,?,NULL)', ('isolated-' + uid, uid))
            db.execute('INSERT INTO research_macro_candidates VALUES (?)', (uid,))
        db.execute('INSERT INTO research_cards VALUES (?,?,?,?,?,?)',
                   ('card-a-second', 'a', 'Original statement a', 'Second paper a', None, '2019'))
        db.execute('INSERT INTO problem_aliases VALUES (?,?)', ('001234', 'a'))
    with closing(sqlite3.connect(editorial)) as db, db:
        for uid in UIDS:
            source_sha = digest('Original statement ' + uid)
            if uid in ('a', 'b'):
                db.execute("UPDATE editorial SET source_hash=?,draft_source_hash=?,title=? WHERE uid=?",
                           (source_sha, source_sha, 'Title ' + uid, uid))
            else:
                db.execute('INSERT INTO editorial VALUES (?,?,?,?,?,?,?,?,?)',
                           (uid, source_sha, source_sha, 'Title ' + uid, draft, 'pending_review', '', 1, 1))
            db.execute('INSERT INTO editorial_machine_review VALUES (?,?,?)', (uid, 1, 'ok'))
    with closing(sqlite3.connect(audit)) as db, db:
        for uid in UIDS:
            source_sha = digest('Original statement ' + uid)
            if uid in ('a', 'b'):
                db.execute("UPDATE body_math_scan SET source_hash=? WHERE uid=?", (source_sha, uid))
            else:
                db.execute('INSERT INTO body_math_scan VALUES (?,?,?,?,0,0)',
                           (uid, source_sha, digest(draft), 1))
            if not db.execute('SELECT 1 FROM body_math_hints WHERE uid=?', (uid,)).fetchone():
                db.execute('INSERT INTO body_math_hints VALUES (?)', (uid,))

    metadata = tmp_path / 'metadata.sqlite'
    with closing(sqlite3.connect(metadata)) as db, db:
        db.executescript("""
            CREATE TABLE msc_code(code,name_zh,name_en);
            CREATE TABLE msc_branch(code,name_zh,name_en);
            CREATE TABLE canonical_problem(canonical_uid,msc_primary,msc_secondary);
            CREATE TABLE problems(id,canonical_uid,msc_primary,msc_secondary_json,arxiv_id,pub_year);
            CREATE TABLE papers(arxiv_id,title,crossref_doi,pub_year);
            CREATE TABLE source_statement_hash(canonical_uid,card_id,sha256);
            CREATE TABLE card_statement_hash(card_id,canonical_uid,sha256);
            INSERT INTO msc_code VALUES ('49Q10','极小曲面','Minimal surfaces');
            INSERT INTO msc_code VALUES ('42B20','奇异与振荡积分','Singular and oscillatory integrals');
            INSERT INTO msc_branch VALUES ('49','变分法','Calculus of variations');
        """)
        for number, uid in enumerate(UIDS, 1):
            statement = 'Original statement ' + uid
            arxiv = f'2401.0000{number}'
            db.execute('INSERT INTO canonical_problem VALUES (?,?,?)', (uid, '49Q10', '["42B20"]'))
            db.execute('INSERT INTO problems VALUES (?,?,?,?,?,?)',
                       ('card-' + uid, uid, '49Q10', '["42B20"]', arxiv, 2024))
            db.execute('INSERT INTO papers VALUES (?,?,?,?)',
                       (arxiv, 'Paper ' + uid, '10.1234/' + uid, 2024))
            db.execute('INSERT INTO source_statement_hash VALUES (?,?,?)',
                       (uid, 'card-' + uid, digest(statement)))
            db.execute('INSERT INTO card_statement_hash VALUES (?,?,?)',
                       ('card-' + uid, uid, digest(statement)))
        db.execute('INSERT INTO problems VALUES (?,?,?,?,?,?)',
                   ('card-a-second', 'a', '49Q10', '["42B20"]', '2401.00005', 2019))
        db.execute('INSERT INTO papers VALUES (?,?,?,?)',
                   ('2401.00005', 'Second paper a', '10.1234/second-a', 2019))
        db.execute('INSERT INTO card_statement_hash VALUES (?,?,?)',
                   ('card-a-second', 'a', digest('Original statement a')))
    return index, editorial, audit, metadata


def _batch_inputs(tmp_path, index, editorial, uids=('a', 'b'), decisions=None):
    decisions = decisions or {}
    archive = tmp_path / 'approved-archive.sqlite'
    release = tmp_path / 'approved-release.csv'
    candidate = tmp_path / 'approved-candidate.json'
    eligibility = tmp_path / 'approved-eligibility.json'
    items = []
    with closing(sqlite3.connect(index)) as index_db, closing(sqlite3.connect(editorial)) as editorial_db:
        for uid in uids:
            statement = index_db.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()[0]
            title, body, version = editorial_db.execute(
                'SELECT title,markdown,revision FROM editorial WHERE uid=?', (uid,)).fetchone()
            items.append({
                'uid': uid,
                'original_card': 'card-' + uid,
                'source_statement': statement,
                'source_sha256': digest(statement),
                'release_version': version,
                'release_title': title,
                'release_body': body,
                'release_sha256': content_digest(title, body),
            })
    with closing(sqlite3.connect(archive)) as db, db:
        db.execute("""CREATE TABLE questions(
            uid TEXT,original_card TEXT,source_statement TEXT,source_sha256 TEXT,
            release_version INTEGER,release_title TEXT,release_body TEXT,release_sha256 TEXT)""")
        db.executemany('INSERT INTO questions VALUES (?,?,?,?,?,?,?,?)',
                       [tuple(item[field] for field in (
                           'uid', 'original_card', 'source_statement', 'source_sha256',
                           'release_version', 'release_title', 'release_body', 'release_sha256'))
                        for item in items])
    with release.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=(
            '规范题号', '代表来源卡', '内测发布版本', '内测正文SHA256', '绑定来源SHA256'))
        writer.writeheader()
        for item in items:
            writer.writerow({'规范题号': item['uid'], '代表来源卡': item['original_card'],
                             '内测发布版本': item['release_version'], '内测正文SHA256': item['release_sha256'],
                             '绑定来源SHA256': item['source_sha256']})
    candidate.write_text(json.dumps(
        {'schema': 'mathesis-trial-candidate-v1', 'batch_id': 's02-synthetic', 'items': items}),
        encoding='utf-8')
    eligibility.write_text(json.dumps({
        'schema': 'mathesis-trial-eligibility-v1', 'batch_id': 's02-synthetic',
        'items': [{'uid': item['uid'], 'decision': decisions.get(item['uid'], 'allow'),
                   'evidence': 'synthetic-approval-' + item['uid']} for item in items],
    }), encoding='utf-8')
    return {'archive': archive, 'release_index': release, 'candidate': candidate, 'eligibility': eligibility}


def test_cli_builds_only_two_approved_uids_and_binds_s01_digests(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    out = tmp_path / 'release'
    command = [sys.executable, '-B', '-m', 'scripts.campus_trial_catalog']
    for name, value in zip(('index', 'editorial', 'audit', 'metadata'), inputs, strict=True):
        command += ['--' + name, str(value)]
    for name, value in approved.items():
        command += ['--' + name.replace('_', '-'), str(value)]
    result = subprocess.run(command + ['--destination', str(out)], check=True, capture_output=True, text=True)
    assert json.loads(result.stdout) == {'eligible': 2, 'retained_in_research_archive': 2}
    selected = {'a', 'b'}
    with closing(sqlite3.connect(out / 'index.sqlite')) as db:
        for table, column in (
                ('problems', 'problem_uid'), ('research_meta', 'uid'), ('sources', 'problem_uid'),
                ('cards', 'problem_uid'), ('problem_aliases', 'problem_uid'),
                ('research_cards', 'canonical_uid'), ('research_macro_candidates', 'uid'),
                ('trial_catalog_papers', 'uid'), ('trial_catalog_directions', 'uid')):
            assert {row[0] for row in db.execute(f'SELECT DISTINCT {column} FROM {table}')} == selected
        assert db.execute('SELECT count(*) FROM users').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM sessions').fetchone()[0] == 0
    with closing(sqlite3.connect(out / 'editorial.sqlite')) as db:
        assert {row[0] for row in db.execute('SELECT uid FROM editorial')} == selected
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone()[0] == 0
    with closing(sqlite3.connect(out / 'audit.sqlite')) as db:
        for table in ('body_math_scan', 'body_math_hints'):
            assert {row[0] for row in db.execute(f'SELECT uid FROM {table}')} == selected
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['approved_batch']['batch_id'] == 's02-synthetic'
    assert set(manifest['approved_batch']['source_digests']) == {
        'archive', 'release_index', 'candidate', 'eligibility'}
    assert set(json.loads((out / 'selection.json').read_text(encoding='utf-8'))) == selected
    assert validate(out / 'index.sqlite', out / 'editorial.sqlite', out / 'audit.sqlite',
                    out / 'manifest.json', full_catalog=True) == frozenset(selected)


def test_cold_restore_starts_twice_and_wrong_mode_is_rejected(tmp_path, monkeypatch):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    original = tmp_path / 'original-package'
    assert build(*inputs, original, **approved)['eligible'] == 2
    names = ('index.sqlite', 'editorial.sqlite', 'audit.sqlite', 'manifest.json', 'selection.json')
    original_digests = {name: sha256_file(original / name) for name in names}
    for name in names[:3]:
        assert not any(Path(str(original / name) + suffix).exists() for suffix in ('-wal', '-shm', '-journal'))

    restored = tmp_path / 'independent-restore'
    shutil.copytree(original, restored)
    assert {name: sha256_file(restored / name) for name in names} == original_digests
    for name in names[:3]:
        with closing(sqlite3.connect(restored / name)) as db:
            assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
            assert db.execute('PRAGMA foreign_key_check').fetchall() == []
    assert validate(restored / 'index.sqlite', restored / 'editorial.sqlite', restored / 'audit.sqlite',
                    restored / 'manifest.json', full_catalog=True) == frozenset({'a', 'b'})

    with closing(sqlite3.connect(restored / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                      VALUES('restore-user','restore-user','restore@example.invalid','x','恢复测试',1)""")
        db.execute("INSERT INTO sessions VALUES('restore-session','restore-user',1,'restore-csrf','2999-01-01T00:00:00Z')")
    settings = {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(restored / 'index.sqlite'),
                'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://trial.example.invalid',
                'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'PROBLEM_TRIAL_FULL_CATALOG': '1',
                'PROBLEM_TRIAL_MANIFEST': str(restored / 'manifest.json'),
                'PROBLEM_EDITORIAL_DB': str(restored / 'editorial.sqlite'),
                'PROBLEM_BODY_AUDIT_DB': str(restored / 'audit.sqlite'),
                'PROBLEM_TRIAL_RELEASE_SELECTION': str(restored / 'selection.json')}
    for name, value in settings.items():
        monkeypatch.setenv(name, value)

    import site_app.internal_archive as module
    for _ in range(2):
        with TestClient(importlib.reload(module).app, base_url=settings['PUBLIC_ORIGIN']) as client:
            assert module.app.state.campus_trial_uids == frozenset({'a', 'b'})
            assert module.app.state.trial_full_catalog is True
            assert client.get('/problems', follow_redirects=False).status_code == 303
            session = {'Cookie': 'session=restore-session'}
            listing = client.get('/problems', headers=session)
            assert listing.status_code == 200
            headings = re.findall(r'<h[12][^>]*>.*?</h[12]>', listing.text, flags=re.DOTALL)
            assert '找到 2 道题' in listing.text, headings
            assert client.get('/api/v1/problems/a', headers=session).status_code == 200
            assert client.get('/api/v1/problems/r', headers=session).status_code == 404
            assert client.get('/api/v1/problems/x', headers=session).status_code == 404

    monkeypatch.setenv('PROBLEM_TRIAL_FULL_CATALOG', '0')
    with pytest.raises(RuntimeError, match='Campus trial requires a matching isolated candidate dataset'):
        importlib.reload(module)
    assert {name: sha256_file(original / name) for name in names} == original_digests
    for name in names[1:]:
        assert sha256_file(restored / name) == original_digests[name]


def test_omitting_s01_inputs_preserves_legacy_full_draft_build(tmp_path):
    inputs = _source_inputs(tmp_path)
    out = tmp_path / 'legacy'
    assert build(*inputs, out) == {'eligible': 3, 'retained_in_research_archive': 1}
    with closing(sqlite3.connect(out / 'index.sqlite')) as db:
        assert {row[0] for row in db.execute('SELECT problem_uid FROM problems')} == {'a', 'b', 'x'}
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    assert 'approved_batch' not in manifest


def test_restricted_s01_record_creates_no_output(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1], uids=('a', 'b', 'r'),
                             decisions={'r': 'restrict'})
    out = tmp_path / 'restricted'
    with pytest.raises(ValueError, match='S01 approved trial batch rejected; blocked=1'):
        build(*inputs, out, **approved)
    assert not out.exists()


def test_partial_s01_inputs_create_no_output(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    approved.pop('eligibility')
    out = tmp_path / 'partial'
    with pytest.raises(ValueError, match='requires all four S01 inputs'):
        build(*inputs, out, **approved)
    assert not out.exists()


def test_source_mismatch_after_s01_check_still_creates_no_output(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    with closing(sqlite3.connect(inputs[1])) as db, db:
        db.execute("UPDATE editorial SET source_hash='mismatch' WHERE uid='b'")
    out = tmp_path / 'mismatch'
    with pytest.raises(ValueError, match='Editorial source or revision mismatch for b'):
        build(*inputs, out, **approved)
    assert not out.exists()


@pytest.mark.parametrize('field', ('source_statement', 'release_version', 'release_title', 'release_body', 'original_card'))
def test_live_source_projection_cannot_drift_from_the_approved_candidate(tmp_path, field):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    if field == 'source_statement':
        changed = 'Changed statement after approval'
        with closing(sqlite3.connect(inputs[0])) as db, db:
            db.execute("UPDATE problems SET statement=? WHERE problem_uid='b'", (changed,))
        with closing(sqlite3.connect(inputs[1])) as db, db:
            db.execute("UPDATE editorial SET source_hash=?,draft_source_hash=? WHERE uid='b'",
                       (digest(changed), digest(changed)))
        with closing(sqlite3.connect(inputs[2])) as db, db:
            db.execute("UPDATE body_math_scan SET source_hash=? WHERE uid='b'", (digest(changed),))
    elif field == 'original_card':
        with closing(sqlite3.connect(inputs[0])) as db, db:
            db.execute("UPDATE research_meta SET rep_card='card-drifted' WHERE uid='b'")
    else:
        column, value = {'release_version': ('revision', 2),
                         'release_title': ('title', 'Changed title'),
                         'release_body': ('markdown', 'Changed body')}[field]
        with closing(sqlite3.connect(inputs[1])) as db, db:
            db.execute(f"UPDATE editorial SET {column}=? WHERE uid='b'", (value,))
    out = tmp_path / ('drift-' + field)
    with pytest.raises(ValueError, match='Approved trial projection mismatch for b'):
        build(*inputs, out, **approved)
    assert not out.exists()


def test_existing_destination_is_never_replaced(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    out = tmp_path / 'existing'
    out.mkdir()
    sentinel = out / 'baseline.txt'
    sentinel.write_text('keep', encoding='utf-8')
    with pytest.raises(FileExistsError):
        build(*inputs, out, **approved)
    assert sentinel.read_text(encoding='utf-8') == 'keep'
    assert list(out.iterdir()) == [sentinel]
