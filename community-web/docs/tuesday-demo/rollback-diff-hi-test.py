import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

DIRECTORY = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, DIRECTORY / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


diff = load("rollback_diff_hi", "rollback-diff-hi-compare.py")
hh = load("rollback_hh", "rollback-revocation-hh-test.py")


@pytest.fixture
def pair(tmp_path):
    old, current = tmp_path / "old.sqlite", tmp_path / "current.sqlite"
    with sqlite3.connect(old) as db:
        db.executescript("""
            CREATE TABLE posts(id INTEGER PRIMARY KEY, state TEXT, body TEXT);
            CREATE TABLE duplicates(value BLOB);
            INSERT INTO posts VALUES(1,'published','private-synthetic-text');
            INSERT INTO duplicates VALUES(X'0102'),(X'0102'),(NULL);
        """)
    shutil.copyfile(old, current)
    return old, current


def test_equal_snapshots_never_authorize_rollback(pair):
    old, current = pair
    before = old.read_bytes(), current.read_bytes()
    result = diff.compare(old, current)
    assert result["comparison"] == "no_difference_detected"
    assert result["rollback_ready"] is False
    assert result["table_row_changes"] == {}
    assert (old.read_bytes(), current.read_bytes()) == before


def test_changed_values_and_duplicate_multiplicity_are_counted_without_content(pair):
    old, current = pair
    with sqlite3.connect(current) as db:
        db.execute("UPDATE posts SET state='withdrawn'")
        db.execute("DELETE FROM duplicates WHERE rowid=(SELECT MIN(rowid) FROM duplicates)")
        db.execute("INSERT INTO posts VALUES(2,'pending','another-secret')")
    result = diff.compare(old, current)
    assert result["comparison"] == "different"
    assert result["table_row_changes"]["posts"] == {"snapshot_only_rows": 1, "current_only_rows": 2}
    assert result["table_row_changes"]["duplicates"] == {"snapshot_only_rows": 1, "current_only_rows": 0}
    assert "secret" not in json.dumps(result) and "private" not in json.dumps(result)
    assert result["rollback_ready"] is False


def test_schema_and_header_differences_are_reported(pair):
    old, current = pair
    with sqlite3.connect(current) as db:
        db.execute("CREATE TABLE new_table(id INTEGER)")
        db.execute("PRAGMA user_version=3")
    result = diff.compare(old, current)
    assert result["comparison"] == "different"
    assert result["schema_or_header_changed"]
    assert result["current_only_tables"] == ["new_table"]


def test_role_and_attachment_bytes_are_compared_without_disclosure(tmp_path):
    old, current = tmp_path / "old.sqlite", tmp_path / "current.sqlite"
    with sqlite3.connect(old) as db:
        db.executescript("""
            CREATE TABLE roles(account TEXT, role TEXT);
            CREATE TABLE attachments(id INTEGER PRIMARY KEY, data BLOB);
            INSERT INTO roles VALUES('synthetic-user','reviewer');
            INSERT INTO attachments VALUES(1,X'010203');
        """)
    shutil.copyfile(old, current)
    with sqlite3.connect(current) as db:
        db.execute("DELETE FROM roles")
        db.execute("UPDATE attachments SET data=X'010204' WHERE id=1")
    result = diff.compare(old, current)
    assert result["table_row_changes"]["roles"] == {"snapshot_only_rows": 1, "current_only_rows": 0}
    assert result["table_row_changes"]["attachments"] == {"snapshot_only_rows": 1, "current_only_rows": 1}
    assert "synthetic-user" not in json.dumps(result)


def test_incomparable_inputs_fail_closed(pair, tmp_path):
    old, current = pair
    with pytest.raises(diff.ComparisonUnavailable):
        diff.compare(old, old)
    sidecar = Path(str(current) + "-wal")
    sidecar.write_bytes(b"test")
    with pytest.raises(diff.ComparisonUnavailable):
        diff.compare(old, current)
    sidecar.unlink()
    corrupt = tmp_path / "corrupt.sqlite"
    corrupt.write_bytes(b"not sqlite")
    script = DIRECTORY / "rollback-diff-hi-compare.py"
    result = subprocess.run([sys.executable, str(script), str(old), str(corrupt)],
                            capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 2
    assert json.loads(result.stdout)["comparison"] == "unavailable"
    assert json.loads(result.stdout)["rollback_ready"] is False
    assert "private-synthetic-text" not in result.stdout + result.stderr


def test_resource_limit_is_inconclusive(pair, monkeypatch):
    old, current = pair
    with sqlite3.connect(current) as db:
        db.executemany("INSERT INTO duplicates VALUES(?)", [(b"a",), (b"b",), (b"c",)])
    monkeypatch.setattr(diff, "MAX_DISTINCT_ROWS", 2)
    with pytest.raises(diff.ComparisonUnavailable):
        diff.compare(old, current)


def test_cli_returns_distinct_results_without_authorization(pair):
    old, current = pair
    script = DIRECTORY / "rollback-diff-hi-compare.py"
    equal = subprocess.run([sys.executable, str(script), str(old), str(current)],
                           capture_output=True, text=True, encoding="utf-8")
    assert equal.returncode == 0
    assert json.loads(equal.stdout)["comparison"] == "no_difference_detected"
    assert json.loads(equal.stdout)["rollback_ready"] is False
    with sqlite3.connect(current) as db:
        db.execute("UPDATE posts SET state='withdrawn'")
    changed = subprocess.run([sys.executable, str(script), str(old), str(current)],
                             capture_output=True, text=True, encoding="utf-8")
    assert changed.returncode == 1
    assert json.loads(changed.stdout)["comparison"] == "different"
    assert json.loads(changed.stdout)["rollback_ready"] is False
    assert "private-synthetic-text" not in changed.stdout + changed.stderr


def test_changed_input_during_read_is_unavailable(pair, monkeypatch):
    old, current = pair
    actual = diff.fingerprint
    calls = 0

    def changed(path):
        nonlocal calls
        calls += 1
        value = actual(path)
        return (value[0], value[1] + (1 if calls > 2 else 0), value[2])

    monkeypatch.setattr(diff, "fingerprint", changed)
    with pytest.raises(diff.ComparisonUnavailable):
        diff.compare(old, current)


@pytest.mark.parametrize("kind", ["floor", "topic"])
def test_actual_v6_moderation_and_new_write_in_offline_backups(tmp_path, kind):
    live = tmp_path / "source.sqlite"
    old = tmp_path / "before.sqlite"
    current = tmp_path / "after.sqlite"
    with TestClient(hh.create_app(hh.settings(live, True))) as client:
        author = hh.login(client, "lin.an@campus.example")
        staff = hh.login(client, "s1@campus.example")
        hh.backup(live, old)
        with sqlite3.connect(live) as db:
            topic_version = db.execute("SELECT version FROM topics WHERE id=102").fetchone()[0]
            post_version = db.execute("SELECT version FROM posts WHERE topic_id=102 AND post_number=3").fetchone()[0]
        if kind == "floor":
            endpoint = "/api/v1/staff/discussions/102/posts/3/actions"
            action = {"action": "withdraw", "expectedVersion": topic_version,
                      "expectedPostVersion": post_version, "intentId": "hi-withdraw-floor",
                      "reason": "synthetic private reason"}
        else:
            endpoint = "/api/v1/staff/discussions/102/actions"
            action = {"action": "withdraw_topic", "expectedVersion": topic_version,
                      "intentId": "hi-withdraw-topic", "reason": "synthetic private reason"}
        response = client.post(endpoint, headers=staff, json=action)
        assert response.status_code == 200, response.text
        response = client.post("/api/v1/discussions/101/replies", headers=author, json={
            "sourceMarkdown": "hi-synthetic-private-content", "intentId": "hi-later-reply",
        })
        assert response.status_code == 200, response.text
        hh.backup(live, current)
    result = diff.compare(old, current)
    assert result["comparison"] == "different"
    assert "posts" in result["table_row_changes"]
    assert "topics" in result["table_row_changes"]
    assert result["rollback_ready"] is False
    assert "hi-synthetic-private-content" not in json.dumps(result)
    assert "synthetic private reason" not in json.dumps(result)
