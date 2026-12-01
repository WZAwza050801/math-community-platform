from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient
import pytest

from ops.staging.snapshot import copy_snapshot
from site_app.config import Settings
from site_app.db import connect, init_db
from site_app.main import create_app


def test_empty_staging_can_read_home_and_search(tmp_path):
    settings = Settings("staging", tmp_path / "new.sqlite", False, "unused-for-this-test", "https://example.test")
    with TestClient(create_app(settings)) as client:
        assert client.get("/").status_code == 200
        home = client.get("/api/v1/home")
        assert home.status_code == 200
        assert home.json()["topTopics"] == []
        assert home.json()["statsAsOf"].endswith("Z")
        assert client.get("/api/v1/search", params={"q": "数论"}).status_code == 200
        assert client.get("/api/v1/demo/mailbox").status_code == 404


def test_wal_backup_and_restore_keep_account_and_refuse_overwrite(tmp_path):
    live = tmp_path / "live.sqlite"
    init_db(live)
    with closing(connect(live)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("INSERT INTO users (forum_user_id, handle, email, password_hash, nickname) VALUES (?, ?, ?, ?, ?)",
                   ("pilot-a", "pilot-a", "pilot-a@example.test", "placeholder", "Pilot A"))
        db.commit()
        backup = tmp_path / "backup.sqlite"
        counts = copy_snapshot(live, backup)
        restored = tmp_path / "restored.sqlite"
        assert copy_snapshot(backup, restored) == counts
        with pytest.raises(FileExistsError):
            copy_snapshot(live, backup)
        with closing(sqlite3.connect(restored)) as check:
            assert check.execute("SELECT forum_user_id, nickname FROM users").fetchall() == [("pilot-a", "Pilot A")]
