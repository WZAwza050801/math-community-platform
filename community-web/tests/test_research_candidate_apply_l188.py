import hashlib
import sqlite3

import pytest

from scripts.research_candidate_apply_l188 import apply, preview
from site_app.problem_editorial_store import digest


def fixture(tmp_path):
    site, editorial = (tmp_path / name for name in ('site.sqlite', 'editorial.sqlite'))
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE problems(problem_uid TEXT PRIMARY KEY,statement TEXT)')
        db.execute("INSERT INTO problems VALUES('p1','For n=2, is x positive?')")
    old = '<!-- problem-markdown-v1 -->\n## Old\n\nOld $x$.'
    new = '<!-- problem-markdown-v1 -->\n## Question\n\nFor $n=2$, is $x$ positive?'
    source_hash = digest('For n=2, is x positive?')
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT PRIMARY KEY,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,
          title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
          CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT,PRIMARY KEY(uid,revision));
          CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER,PRIMARY KEY(uid,revision));
          CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT '2026-11-29',PRIMARY KEY(uid,revision,model));''')
        db.execute("INSERT INTO editorial VALUES('p1',1,?,?,'Old',?,'pending_review',1,'old')", (source_hash, source_hash, old))
        db.execute("INSERT INTO editorial_history VALUES('p1',1,?,'Old',?,'pending_review','old')", (source_hash, old))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'old-model','needs_revision','check','{}')", (source_hash,))
    item = {'uid': 'p1', 'revision': 1, 'source_hash': source_hash, 'draft_sha256': digest(old),
            'title': 'Question', 'markdown': new, 'candidate_sha256': hashlib.sha256(new.encode()).hexdigest(),
            'model': 'deepseek-flash', 'generation_usage': {}, 'review_usage': {},
            'source_check': 'source_summary_compared_not_expert_review', 'manual_changes': []}
    return site, editorial, {'format': 'research-candidate-drafts-l188-v1', 'items': [item]}


def test_candidate_applies_with_history_inherited_findings_and_idempotence(tmp_path, monkeypatch):
    site, editorial, bundle = fixture(tmp_path)
    monkeypatch.setattr('scripts.research_candidate_apply_l188.backup', lambda *args: None)
    assert preview(bundle, site, editorial) == {'ready': 1, 'already_applied': 0}
    assert apply(bundle, site, editorial, tmp_path / 'm', tmp_path / 'r', tmp_path / 'backup')['applied'] == 1
    assert preview(bundle, site, editorial) == {'ready': 0, 'already_applied': 1}
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT revision,status FROM editorial WHERE uid='p1'").fetchone() == (2, 'pending_review')
        assert db.execute("SELECT count(*) FROM editorial_history WHERE uid='p1'").fetchone()[0] == 2
        assert db.execute("SELECT verdict FROM editorial_machine_review WHERE uid='p1' AND revision=2").fetchone()[0] == 'needs_revision'
        db.execute("UPDATE editorial SET markdown='changed' WHERE uid='p1'")
    with pytest.raises(ValueError, match='changed'):
        preview(bundle, site, editorial)


def test_candidate_rejects_unsupported_content_and_preserves_source(tmp_path):
    site, editorial, bundle = fixture(tmp_path)
    bundle['items'][0]['markdown'] = '<!-- problem-markdown-v1 -->\n## Question\n\nNo number.'
    bundle['items'][0]['candidate_sha256'] = digest(bundle['items'][0]['markdown'])
    with pytest.raises(ValueError):
        preview(bundle, site, editorial)
    with sqlite3.connect(site) as db:
        assert db.execute("SELECT statement FROM problems WHERE problem_uid='p1'").fetchone()[0] == 'For n=2, is x positive?'


def test_candidate_rejects_title_edits_without_revision(tmp_path):
    site, editorial, bundle = fixture(tmp_path)
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET title='Changed' WHERE uid='p1'")
    with pytest.raises(ValueError, match='changed'):
        preview(bundle, site, editorial)


def test_failed_history_insert_rolls_back_draft_and_audit(tmp_path, monkeypatch):
    site, editorial, bundle = fixture(tmp_path)
    monkeypatch.setattr('scripts.research_candidate_apply_l188.backup', lambda *args: None)
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TRIGGER fail_history BEFORE INSERT ON editorial_history WHEN NEW.revision=2
                      BEGIN SELECT RAISE(ABORT,'injected failure'); END''')
    with pytest.raises(sqlite3.IntegrityError):
        apply(bundle, site, editorial, tmp_path / 'm', tmp_path / 'r', tmp_path / 'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT revision,title FROM editorial WHERE uid='p1'").fetchone() == (1, 'Old')
        assert db.execute('SELECT count(*) FROM editorial_math_audit').fetchone()[0] == 0
