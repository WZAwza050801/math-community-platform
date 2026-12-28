from contextlib import closing
import sqlite3

import pytest

from scripts.campus_trial_backup import copy_dataset, restore_isolated, verify
from scripts.campus_trial_build import build
from test_campus_trial_build import sample_inputs


def test_isolated_restore_preserves_snapshot_and_does_not_replace_current(tmp_path):
    inputs = sample_inputs(tmp_path)
    source = tmp_path / 'site'
    build(*inputs, source)
    index = source / 'index.sqlite'
    with closing(sqlite3.connect(index)) as db, db:
        db.execute("INSERT INTO users(forum_user_id,handle,email,password_hash,nickname) VALUES('u','user','user@example.invalid','x','User')")
    backup = tmp_path / 'backup'
    paths = [index, source / 'editorial.sqlite', source / 'audit.sqlite', inputs[3]]
    assert copy_dataset(paths, backup)['rollback_ready'] is False
    with closing(sqlite3.connect(index)) as db, db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='u'")
    restored = tmp_path / 'restored'
    assert restore_isolated(backup, restored)['rollback_ready'] is False
    with closing(sqlite3.connect(restored / 'index.sqlite')) as db:
        assert db.execute("SELECT closed FROM users WHERE forum_user_id='u'").fetchone()[0] == 0
    with closing(sqlite3.connect(index)) as db:
        assert db.execute("SELECT closed FROM users WHERE forum_user_id='u'").fetchone()[0] == 1
    with pytest.raises(FileExistsError):
        restore_isolated(backup, source)


def test_corrupt_backup_is_rejected_before_restore(tmp_path):
    inputs = sample_inputs(tmp_path)
    source = tmp_path / 'site'
    build(*inputs, source)
    backup = tmp_path / 'backup'
    copy_dataset([source / 'index.sqlite', source / 'editorial.sqlite', source / 'audit.sqlite', inputs[3]], backup)
    with (backup / 'audit.sqlite').open('ab') as stream:
        stream.write(b'corrupt')
    with pytest.raises(ValueError, match='checksum'):
        verify(backup)
    with pytest.raises(ValueError, match='checksum'):
        restore_isolated(backup, tmp_path / 'restore')
    assert not (tmp_path / 'restore').exists()
