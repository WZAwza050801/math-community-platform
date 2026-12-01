import sqlite3
from contextlib import closing

import pytest

from site_app.internal_archive_builder import build
from site_app.problem_editorial_store import digest, initialize, save_draft
from site_app.research_metadata_l188 import TABLES, project
from site_app.research_refresh_l188 import apply, preview


def source(path, records):
    with sqlite3.connect(path) as db:
        for table, fields in TABLES.items():
            db.execute(f'CREATE TABLE "{table}" (' + ','.join(f'"{c}"' for c in fields) + ')')
        db.executescript('''ALTER TABLE problems ADD COLUMN self_contained TEXT;
            CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
            CREATE TABLE canon_verdicts(a_id,b_id,verdict);
            CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);
            INSERT INTO papers(arxiv_id,title) VALUES('1234.56789','Example paper');''')
        for uid, card, text in records:
            db.execute('INSERT INTO canonical_problem(canonical_uid,rep_card_id,status,review_state) VALUES(?,?,?,?)',
                       (uid, card, 'open', 'draft'))
            db.execute('''INSERT INTO problems(id,canonical_uid,self_contained,arxiv_id,msc_primary)
                          VALUES(?,?,?,?,?)''', (card, uid, text, '1234.56789', '14A05'))


def setup_pair(tmp_path):
    old, new = tmp_path / 'old.sqlite', tmp_path / 'new.sqlite'
    target, candidate, metadata, editorial = [tmp_path / n for n in ('site.sqlite', 'candidate.sqlite', 'metadata.sqlite', 'editorial.sqlite')]
    source(old, [('p1', 'c1', 'Old statement')])
    source(new, [('p1', 'c1', 'New statement'), ('p2', 'c2', 'A second problem')])
    build(old, target)
    build(new, candidate)
    project(new, metadata)
    initialize(target, editorial)
    save_draft(editorial, 'p1', digest('Old statement'), 'Prior draft',
               '<!-- problem-markdown-v1 -->\n## Prior draft\n\nOriginal reading.', 'manual')
    with sqlite3.connect(target) as db:
        db.executescript('''
          INSERT INTO users(forum_user_id,handle,email,password_hash,nickname) VALUES('u1','user1','u1@example.invalid','hash','Test');
          INSERT INTO communities VALUES('community','community','Group','Community','Description',1,'public',0,0,'[]');
          INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version) VALUES(1,'community','Discussion','u1','published','public',0,1);
          INSERT INTO posts(id,topic_id,post_number,author_id,source_markdown,state,created_at,version) VALUES(1,1,1,'u1','User discussion','published','2026-01-01',1);
          INSERT INTO topic_problems VALUES('p1',1,1);
          INSERT INTO bookmark_groups VALUES('u1','g1','Default','default','2026-01-01');
          INSERT INTO topic_bookmarks(user_id,topic_id,group_id,created_at) VALUES('u1',1,'g1','2026-01-01');
        ''')
    return target, candidate, metadata, editorial


def test_refresh_preserves_discussions_and_drafts_and_can_replay(tmp_path):
    target, candidate, metadata, editorial = setup_pair(tmp_path)
    plan = preview(target, candidate, metadata)
    assert not plan['blocked'] and plan['new_problems'] == 1 and plan['changed_statements'] == 1
    result = apply(target, candidate, metadata, editorial, tmp_path / 'backup-1')
    assert result['replayed'] is False and result['editorial']['changed'] == 1
    with sqlite3.connect(target) as db:
        assert db.execute("SELECT statement FROM problems WHERE problem_uid='p1'").fetchone()[0] == 'New statement'
        assert db.execute('SELECT source_markdown FROM posts').fetchone()[0] == 'User discussion'
        assert db.execute('SELECT problem_uid,topic_id FROM topic_problems').fetchall() == [('p1', 1)]
        assert db.execute('SELECT user_id,topic_id FROM topic_bookmarks').fetchall() == [('u1', 1)]
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT status,markdown FROM editorial WHERE uid='p1'").fetchone() == ('stale', '<!-- problem-markdown-v1 -->\n## Prior draft\n\nOriginal reading.')
        assert db.execute("SELECT status FROM editorial WHERE uid='p2'").fetchone()[0] == 'pending'
        assert db.execute("SELECT count(*) FROM editorial_history WHERE uid='p1'").fetchone()[0] == 1
    with sqlite3.connect(tmp_path / 'backup-1/site.sqlite') as db:
        assert db.execute("SELECT statement FROM problems WHERE problem_uid='p1'").fetchone()[0] == 'Old statement'
        assert db.execute('SELECT source_markdown FROM posts').fetchone()[0] == 'User discussion'
    replay = apply(target, candidate, metadata, editorial, tmp_path / 'backup-2')
    assert replay['replayed'] and replay['editorial']['changed'] == 0
    with sqlite3.connect(target) as db:
        db.execute("UPDATE problems SET statement='Unexpected mutation' WHERE problem_uid='p1'")
    with pytest.raises(ValueError, match='no longer matches'):
        apply(target, candidate, metadata, editorial, tmp_path / 'backup-3')


def test_refresh_refuses_removed_records_and_metadata_mismatch(tmp_path):
    target, candidate, metadata, editorial = setup_pair(tmp_path)
    old_meta = tmp_path / 'old-meta.sqlite'
    project(tmp_path / 'old.sqlite', old_meta)
    assert preview(target, candidate, old_meta)['blocked']
    removed_source = tmp_path / 'removed.sqlite'
    removed_index, removed_meta = tmp_path / 'removed-index.sqlite', tmp_path / 'removed-meta.sqlite'
    source(removed_source, [])
    build(removed_source, removed_index)
    project(removed_source, removed_meta)
    assert preview(target, removed_index, removed_meta)['removed_problems'] == 1
    with pytest.raises(ValueError, match='failed reconciliation'):
        apply(target, removed_index, removed_meta, editorial, tmp_path / 'not-created')
    assert not (tmp_path / 'not-created').exists()


def test_interrupted_editorial_sync_is_safe_and_repeatable(tmp_path, monkeypatch):
    import site_app.research_refresh_l188 as module
    target, candidate, metadata, editorial = setup_pair(tmp_path)
    real_initialize = module.initialize
    def fail(*args):
        raise OSError('simulated outage')
    monkeypatch.setattr(module, 'initialize', fail)
    with pytest.raises(RuntimeError, match='Website update committed'):
        apply(target, candidate, metadata, editorial, tmp_path / 'backup-before-outage')
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT source_hash FROM editorial WHERE uid='p1'").fetchone()[0] == digest('Old statement')
    monkeypatch.setattr(module, 'initialize', real_initialize)
    result = apply(target, candidate, metadata, editorial, tmp_path / 'backup-after-outage')
    assert result['replayed'] and result['editorial']['changed'] == 1


def test_metadata_switch_backs_up_old_version_and_preserves_user_data(tmp_path):
    target, candidate, metadata, editorial = setup_pair(tmp_path)
    active = tmp_path / 'active-metadata.sqlite'
    project(tmp_path / 'old.sqlite', active)
    result = apply(target, candidate, metadata, editorial, tmp_path / 'backup-switch', active)
    assert result['metadata_activated'] is True
    with sqlite3.connect(active) as db:
        assert db.execute('SELECT count(*) FROM card_statement_hash').fetchone()[0] == 2
    with sqlite3.connect(tmp_path / 'backup-switch/metadata.sqlite') as db:
        assert db.execute('SELECT count(*) FROM card_statement_hash').fetchone()[0] == 1
    with sqlite3.connect(target) as db:
        assert db.execute('SELECT source_markdown FROM posts').fetchone()[0] == 'User discussion'


def test_interrupted_metadata_switch_can_resume_without_losing_review_history(tmp_path, monkeypatch):
    import site_app.research_refresh_l188 as module
    target, candidate, metadata, editorial = setup_pair(tmp_path)
    active = tmp_path / 'active-metadata.sqlite'
    project(tmp_path / 'old.sqlite', active)
    replace = module.os.replace
    def fail(*args):
        raise OSError('simulated cutover failure')
    monkeypatch.setattr(module.os, 'replace', fail)
    with pytest.raises(RuntimeError, match='resume metadata activation'):
        apply(target, candidate, metadata, editorial, tmp_path / 'backup-failed-switch', active)
    with closing(sqlite3.connect(active)) as db:
        assert db.execute('SELECT count(*) FROM card_statement_hash').fetchone()[0] == 1
    monkeypatch.setattr(module.os, 'replace', replace)
    result = apply(target, candidate, metadata, editorial, tmp_path / 'backup-resume-switch', active)
    assert result['replayed'] and result['metadata_activated']
    with sqlite3.connect(active) as db:
        assert db.execute('SELECT count(*) FROM card_statement_hash').fetchone()[0] == 2
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT count(*) FROM editorial_history WHERE uid='p1'").fetchone()[0] == 1


def test_refresh_refuses_concurrent_operator_and_wrong_metadata_file(tmp_path):
    target, candidate, metadata, editorial = setup_pair(tmp_path)
    lock = target.with_name('.' + target.name + '.l188-refresh.lock')
    lock.write_text('another operator', encoding='ascii')
    with pytest.raises(FileExistsError):
        apply(target, candidate, metadata, editorial, tmp_path / 'no-backup')
    assert lock.read_text(encoding='ascii') == 'another operator'
    assert not (tmp_path / 'no-backup').exists()
    lock.unlink()
    with pytest.raises(ValueError, match='cannot replace'):
        apply(target, candidate, metadata, editorial, tmp_path / 'no-backup', target)
    assert not (tmp_path / 'no-backup').exists()
