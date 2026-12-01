from concurrent.futures import ThreadPoolExecutor

import pytest

from site_app.db import (
    _LEGACY_ATTACHMENT_DDL,
    _LEGACY_UPLOAD_DDL,
    _attachment_ddl_signature,
    connect,
    init_db,
    seed_demo,
)


def make_legacy(path, *, custom_constraint=False):
    init_db(path)
    with connect(path) as conn:
        seed_demo(conn)
        rows = [tuple(row) for row in conn.execute('SELECT * FROM attachments ORDER BY id')]
        conn.execute('DROP TABLE attachments')
        conn.execute('DROP TABLE attachment_uploads')
        ddl = _LEGACY_ATTACHMENT_DDL
        if custom_constraint:
            ddl = ddl.replace('name TEXT NOT NULL', "name TEXT NOT NULL CHECK(name <> 'CUSTOM_GUARD')")
        conn.execute(ddl)
        conn.execute(_LEGACY_UPLOAD_DDL)
        conn.executemany('INSERT INTO attachments VALUES (?,?,?,?,?,?,?)', rows)
        conn.execute("INSERT INTO attachment_uploads (id,actor_id,intent_id,body_hash,content,created_at,expires_at) "
                     "VALUES ('img-test','user-a','legacy-draft','digest',x'010203','2026','9999')")


def schema_and_rows(path):
    with connect(path) as conn:
        schema = [tuple(row) for row in conn.execute("SELECT name,sql FROM sqlite_master WHERE type='table' "
                                                      "AND name IN ('attachments','attachment_uploads') ORDER BY name")]
        files = [tuple(row) for row in conn.execute('SELECT * FROM attachments ORDER BY id')]
        drafts = [tuple(row) for row in conn.execute('SELECT * FROM attachment_uploads ORDER BY id')]
        return schema, files, drafts


def test_partial_upgrade_is_rejected_without_altering_attachments(tmp_path):
    path = tmp_path / 'partial.sqlite'
    make_legacy(path)
    with connect(path) as conn:
        conn.execute('ALTER TABLE attachment_uploads ADD COLUMN name TEXT')
        conn.execute("ALTER TABLE attachment_uploads ADD COLUMN media_type TEXT NOT NULL DEFAULT 'image/png'")
    before = schema_and_rows(path)
    with pytest.raises(RuntimeError, match='附件表结构与当前版本不一致'):
        init_db(path)
    assert schema_and_rows(path) == before


def test_custom_legacy_constraint_is_not_silently_discarded(tmp_path):
    path = tmp_path / 'custom.sqlite'
    make_legacy(path, custom_constraint=True)
    before = schema_and_rows(path)
    with pytest.raises(RuntimeError, match='无法确认的约束或定义'):
        init_db(path)
    assert schema_and_rows(path) == before


def test_legacy_upgrade_can_run_concurrently_and_retains_existing_rows(tmp_path):
    path = tmp_path / 'old.sqlite'
    make_legacy(path)
    _, files, drafts = schema_and_rows(path)
    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(lambda _: init_db(path), range(2)))
    with connect(path) as conn:
        assert [tuple(row) for row in conn.execute('SELECT * FROM attachments ORDER BY id')] == files
        assert conn.execute("SELECT content,media_type FROM attachment_uploads WHERE id='img-test'").fetchone()[:] == (drafts[0][4], 'image/png')
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not conn.execute('PRAGMA foreign_key_check').fetchall()


def test_ddl_normalization_preserves_quoted_literal_and_identifier_contents():
    assert _attachment_ddl_signature("CREATE TABLE x (name TEXT CHECK(name='a b'))") != _attachment_ddl_signature("CREATE TABLE x (name TEXT CHECK(name='ab'))")
    assert _attachment_ddl_signature('CREATE TABLE x ("a b" TEXT)') != _attachment_ddl_signature('CREATE TABLE x (ab TEXT)')
