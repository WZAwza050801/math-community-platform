import json
import sqlite3

import pytest

from scripts.research_machine_import_l188 import apply, preview
from site_app.problem_editorial_store import digest


def test_import_binds_review_to_exact_source_and_draft_and_is_idempotent(tmp_path, monkeypatch):
    site, editorial = (tmp_path / name for name in ('site.sqlite', 'editorial.sqlite'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY, statement TEXT)')
        db.execute("INSERT INTO problems VALUES('p1','source')")
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT PRIMARY KEY,revision INTEGER,source_hash TEXT,
          draft_source_hash TEXT,markdown TEXT,status TEXT,in_source INTEGER);
          CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,
          notes TEXT,usage TEXT,reviewed_at TEXT,PRIMARY KEY(uid,revision,model));''')
        db.execute("INSERT INTO editorial VALUES('p1',1,?,?,?,'pending_review',1)", (digest('source'), digest('source'), 'draft'))
    row = {'uid': 'p1', 'revision': 1, 'source_hash': digest('source'), 'draft_sha256': digest('draft'),
           'model': 'deepseek-flash', 'verdict': 'needs_revision', 'notes': 'Compare a condition.',
           'usage': {'prompt_tokens': 10, 'completion_tokens': 3}, 'reviewed_at': '2026-11-29 10:00:00'}
    bundle = {'format': 'research-machine-review-l188-v1', 'items': [row]}
    monkeypatch.setattr('scripts.research_machine_import_l188.backup', lambda *args: None)
    assert preview(bundle, site, editorial) == {'ready': 1, 'already_applied': 0}
    assert apply(bundle, site, editorial, tmp_path / 'm', tmp_path / 'r', tmp_path / 'backup')['applied'] == 1
    assert preview(bundle, site, editorial) == {'ready': 0, 'already_applied': 1}
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT verdict,notes,usage FROM editorial_machine_review').fetchone() == (
            'needs_revision', row['notes'], json.dumps(row['usage'], sort_keys=True))
        db.execute("UPDATE editorial SET markdown='changed' WHERE uid='p1'")
    with pytest.raises(ValueError, match='changed'):
        preview(bundle, site, editorial)


def test_review_for_manual_draft_does_not_change_its_status(tmp_path, monkeypatch):
    site, editorial = (tmp_path / name for name in ('site.sqlite', 'editorial.sqlite'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY,statement TEXT)')
        db.execute("INSERT INTO problems VALUES('p1','source')")
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT PRIMARY KEY,revision INTEGER,source_hash TEXT,
          draft_source_hash TEXT,markdown TEXT,status TEXT,in_source INTEGER);
          CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,
          notes TEXT,usage TEXT,reviewed_at TEXT,PRIMARY KEY(uid,revision,model));''')
        db.execute("INSERT INTO editorial VALUES('p1',1,?,?,?,'draft',1)", (digest('source'), digest('source'), 'draft'))
    row = {'uid': 'p1', 'revision': 1, 'source_hash': digest('source'), 'draft_sha256': digest('draft'),
           'model': 'deepseek-flash', 'verdict': 'needs_revision', 'notes': 'Check source.',
           'usage': {'prompt_tokens': 10, 'completion_tokens': 3}, 'reviewed_at': '2026-11-29 10:00:00'}
    monkeypatch.setattr('scripts.research_machine_import_l188.backup', lambda *args: None)
    apply({'format': 'research-machine-review-l188-v1', 'items': [row]}, site, editorial,
          tmp_path / 'm', tmp_path / 'r', tmp_path / 'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT status FROM editorial WHERE uid='p1'").fetchone()[0] == 'draft'


def test_import_rejects_duplicate_items_and_invalid_model(tmp_path):
    site, editorial = (tmp_path / name for name in ('site.sqlite', 'editorial.sqlite'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT,statement TEXT)')
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT)')
    with pytest.raises(ValueError):
        preview({'format': 'research-machine-review-l188-v1', 'items': [{'model': 'untrusted'}]}, site, editorial)


def test_targeted_review_is_only_an_uncertainty_flag(tmp_path, monkeypatch):
    site, editorial = (tmp_path / name for name in ('site.sqlite', 'editorial.sqlite'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY, statement TEXT)')
        db.execute("INSERT INTO problems VALUES('p1','source')")
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT PRIMARY KEY,revision INTEGER,source_hash TEXT,
          draft_source_hash TEXT,markdown TEXT,status TEXT,in_source INTEGER);
          CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,
          notes TEXT,usage TEXT,reviewed_at TEXT,PRIMARY KEY(uid,revision,model));''')
        db.execute("INSERT INTO editorial VALUES('p1',1,?,?,?,'pending_review',1)", (digest('source'), digest('source'), 'draft'))
    row = {'uid': 'p1', 'revision': 1, 'source_hash': digest('source'), 'draft_sha256': digest('draft'),
           'model': 'l188-targeted:deepseek-flash:overline-v1', 'verdict': 'pass', 'notes': 'targeted',
           'usage': {'prompt_tokens': 10, 'completion_tokens': 3}, 'reviewed_at': '2026-11-29 10:00:00'}
    bundle = {'format': 'research-machine-review-l188-v1', 'items': [row]}
    with pytest.raises(ValueError):
        preview(bundle, site, editorial)
    row['verdict'] = 'needs_revision'
    monkeypatch.setattr('scripts.research_machine_import_l188.backup', lambda *args: None)
    assert apply(bundle, site, editorial, tmp_path/'m', tmp_path/'r', tmp_path/'backup')['applied'] == 1
    assert preview(bundle, site, editorial)['already_applied'] == 1


def test_import_rolls_back_entire_batch_on_late_write_failure(tmp_path, monkeypatch):
    site, editorial = (tmp_path / name for name in ('site.sqlite', 'editorial.sqlite'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY,statement TEXT)')
        db.executemany('INSERT INTO problems VALUES(?,?)', [('a', 'source'), ('b', 'source')])
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT PRIMARY KEY,revision INTEGER,source_hash TEXT,
          draft_source_hash TEXT,markdown TEXT,status TEXT,in_source INTEGER);
          CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,
          notes TEXT,usage TEXT,reviewed_at TEXT,PRIMARY KEY(uid,revision,model));
          CREATE TRIGGER fail_second BEFORE INSERT ON editorial_machine_review WHEN NEW.uid='b'
          BEGIN SELECT RAISE(ABORT,'injected failure'); END;''')
        db.executemany('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)',
                       [(uid, 1, digest('source'), digest('source'), 'draft', 'pending_review', 1) for uid in ('a', 'b')])
    bundle = {'format': 'research-machine-review-l188-v1', 'items': [
        {'uid': uid, 'revision': 1, 'source_hash': digest('source'), 'draft_sha256': digest('draft'),
         'model': 'deepseek-flash', 'verdict': 'pass', 'notes': 'Checked.',
         'usage': {'prompt_tokens': 1, 'completion_tokens': 1}, 'reviewed_at': '2026-11-29 10:00:00'} for uid in ('a', 'b')]}
    monkeypatch.setattr('scripts.research_machine_import_l188.backup', lambda *args: None)
    with pytest.raises(sqlite3.IntegrityError):
        apply(bundle, site, editorial, tmp_path / 'm', tmp_path / 'r', tmp_path / 'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT count(*) FROM editorial_machine_review').fetchone()[0] == 0
