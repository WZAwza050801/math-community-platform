"""Rehearse SQLite recovery only on a newly created, disposable synthetic site."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from site_app.config import Settings
from site_app.main import create_app


def _settings(path: Path, seed: bool) -> Settings:
    return Settings(env="test", db_path=path, demo_fixtures=seed,
                    session_secret="synthetic-rehearsal-only", public_origin="http://127.0.0.1:8000")


def _login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
    response.raise_for_status()
    return {"Authorization": "Bearer " + response.json()["token"]}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _backup(source: Path, destination: Path) -> None:
    # Source exists in our temporary directory; mode=ro prevents accidental creation.
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)


def _run_rehearsal(root: Path) -> dict:
    # The parent creates a fresh temporary directory; never accept an existing database.
    if not root.is_dir() or any(root.iterdir()):
        raise ValueError("rehearsal directory must be empty")
    live, snapshot, restored = (root / name for name in ("live.sqlite", "snapshot.sqlite", "restored.sqlite"))
    with TestClient(create_app(_settings(live, True))) as source:
        reporter = _login(source, "lin.an@campus.example")
        subject = _login(source, "qiao.bei@outside.example")
        staff = _login(source, "s1@campus.example")
        report = source.post("/api/v1/reports", headers=reporter, json={
            "topicId": 102, "postNumber": 2, "ruleCode": "abuse",
            "note": "合成恢复演练", "intentId": "recovery-report-01",
        })
        report.raise_for_status()
        decision = source.post("/api/v1/staff/decisions", headers=staff, json={
            "reportId": report.json()["reportId"], "action": "uphold",
            "reason": "合成恢复演练", "pointsDelta": -1,
            "expectedVersion": 1, "intentId": "recovery-decision-01",
        })
        decision.raise_for_status()
        before = source.get("/api/v1/me/reputation", headers=subject)
        before.raise_for_status()
        reputation_before = before.json()["netPoints"]

        snapshot_time = datetime.now(UTC).isoformat()
        _backup(live, snapshot)
        later = source.post("/api/v1/discussions/102/replies", headers=reporter, json={
            "sourceMarkdown": "合成快照之后的写入", "intentId": "recovery-after-snapshot",
        })
        later.raise_for_status()
        later_number = later.json()["postNumber"]
        later_on_source = source.get("/api/v1/discussions/102", params={"postNumber": later_number})
        later_on_source.raise_for_status()

        started = time.monotonic()
        _backup(snapshot, restored)
        hashes_match = _digest(snapshot) == _digest(restored)
        with closing(sqlite3.connect(restored)) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        with TestClient(create_app(_settings(restored, False))) as target:
            floor = target.get("/api/v1/discussions/102", params={"postNumber": 3})
            floor.raise_for_status()
            hidden = target.get("/api/v1/discussions/102", params={"postNumber": 11})
            hidden.raise_for_status()
            problem = target.get("/api/v1/problems/Q-A")
            problem.raise_for_status()
            restored_user = _login(target, "qiao.bei@outside.example")
            reputation = target.get("/api/v1/me/reputation", headers=restored_user)
            reputation.raise_for_status()
            absent = target.get("/api/v1/discussions/102", params={"postNumber": later_number})
            absent.raise_for_status()
            elapsed = time.monotonic() - started
            return {
                "snapshot_time_utc": snapshot_time,
                "snapshot_sha256": _digest(snapshot),
                "hashes_match": hashes_match,
                "integrity": integrity,
                "floor": "102#3" if floor.json()["targetState"] == "visible" else "unavailable",
                "problem_status": problem.json()["overallStatus"],
                "withdrawn_floor_hidden": hidden.json()["targetState"] == "withdrawn" and "FLOOR11-SECRET" not in hidden.text,
                "reputation_before": reputation_before,
                "reputation_restored": reputation.json()["netPoints"],
                "source_later_visible": later_on_source.json()["targetState"] == "visible",
                "later_write_absent": absent.json()["targetState"] == "missing",
                "recovery_seconds": round(elapsed, 3),
                "scope": "disposable synthetic SQLite only",
            }



def run_rehearsal() -> dict:
    # Run the app in a child so Windows releases all DB handles before cleanup.
    with tempfile.TemporaryDirectory(prefix="community-synthetic-recovery-") as directory:
        completed = subprocess.run(
            [sys.executable, "-m", "ops.recovery_rehearsal", "--internal-worker", directory],
            check=True, capture_output=True,
        )
        return json.loads(completed.stdout)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-worker":
        worker_root = Path(sys.argv[2]).resolve()
        if worker_root.parent != Path(tempfile.gettempdir()).resolve() or not worker_root.name.startswith("community-synthetic-recovery-"):
            raise SystemExit("invalid temporary directory")
        print(json.dumps(_run_rehearsal(worker_root), ensure_ascii=False))
        raise SystemExit(0)
    if len(sys.argv) != 1:
        raise SystemExit("no arguments are supported")
    result = run_rehearsal()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not (result["hashes_match"] and result["integrity"] == "ok"
            and result["floor"] == "102#3" and result["problem_status"] == "pending_verification"
            and result["withdrawn_floor_hidden"] and result["later_write_absent"]
            and result["source_later_visible"]
            and result["reputation_before"] == result["reputation_restored"]):
        raise SystemExit(1)
