"""S10 D05: complete synthetic identity matrix for private trial read paths."""
from __future__ import annotations

from contextlib import closing
import importlib
import json
import os
from pathlib import Path
import sqlite3
from urllib.parse import urlencode

from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from site_app.pilot_mail import password_hash
from site_app.trial_research_archive import document_ref
from test_trial_catalog_selection import _batch_inputs, _source_inputs
from test_trial_research_archive import PDF, TEX, _make_archive


ORIGIN = "https://trial.example.invalid"
PASSWORD = "d05-synthetic-password"
PRIVATE_CORRECTION = "D05私人纠错内容-不得泄露"
PDF_REF = document_ref("paper-shared")
TEX_REF = document_ref("tex-b")
PAPER_REF = document_ref("shared")


def _seed_users(root):
    users = (
        ("member", 1, 0, 1),
        ("unverified", 0, 0, 1),
        ("revoked", 1, 0, 1),
        # Account closure in this project is represented by closed=1; old cookies are rejected.
        ("closed", 0, 1, 0),
    )
    with closing(sqlite3.connect(root / "index.sqlite")) as db, db:
        for actor, verified, closed, eligible in users:
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                           campus_eligible,email_verified,closed,roles) VALUES(?,?,?,?,?,?,?,?,'[]')""",
                       (actor, actor, actor + "@example.invalid", password_hash(PASSWORD), actor,
                        eligible, verified, closed))
            db.execute("INSERT INTO sessions VALUES(?,?,1,?,?)",
                       (actor, actor, actor, "2999-01-01T00:00:00Z"))


def _entries(receipt):
    query = urlencode({"q": "Title a", "paper": "Paper a", "year_from": "2024",
                       "year_to": "2024", "direction": "49Q10"})
    search = urlencode({"q": "Title a", "scope": "problem"})
    return [
        {"name": "list", "method": "GET", "path": "/problems", "positive": 200},
        {"name": "combined-query", "method": "GET", "path": "/problems?" + query, "positive": 200},
        {"name": "detail", "method": "GET", "path": "/problems/a", "positive": 200},
        {"name": "detail-api", "method": "GET", "path": "/api/v1/problems/a", "positive": 200},
        {"name": "search-api", "method": "GET", "path": "/api/v1/search?" + search, "positive": 200},
        {"name": "access-api", "method": "GET", "path": "/api/v1/campus-trial-access", "positive": 204},
        {"name": "papers", "method": "GET", "path": "/papers", "positive": 200},
        {"name": "paper-backlink", "method": "GET", "path": "/papers/" + PAPER_REF, "positive": 200},
        {"name": "discussion-backlink", "method": "GET", "path": "/internal/problems/a/discuss", "positive": 200},
        {"name": "pdf-page", "method": "GET", "path": f"/problems/a/evidence/{PDF_REF}", "positive": 200},
        {"name": "pdf-content", "method": "GET", "path": f"/problems/a/evidence/{PDF_REF}/content", "positive": 200},
        {"name": "pdf-access", "method": "GET", "path": f"/api/v1/problems/a/evidence/{PDF_REF}/access", "positive": 204},
        {"name": "tex-content", "method": "GET", "path": f"/problems/b/evidence/{TEX_REF}/content", "positive": 200},
        {"name": "tex-access", "method": "GET", "path": f"/api/v1/problems/b/evidence/{TEX_REF}/access", "positive": 204},
        {"name": "private-receipt", "method": "GET", "path": receipt, "positive": 200},
        {"name": "export-page", "method": "GET", "path": "/account/export", "positive": 200},
        {"name": "export-download", "method": "POST", "path": "/account/export", "positive": 200},
    ]


def _request(client, entry, actor):
    data = None
    if entry["method"] == "POST":
        data = {"csrf": actor, "handle": actor, "password": PASSWORD}
    return client.request(entry["method"], entry["path"], data=data, follow_redirects=False)


def _expected_rejection(actor, entry):
    if actor == "anonymous":
        return 401 if entry["method"] != "GET" or entry["path"].startswith("/api/") else 303
    return 403


def test_d05_all_rejected_identities_close_every_private_read_and_export_path(tmp_path, monkeypatch):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    evidence_root = Path(os.environ.get("MATHESIS_D05_ROOT", tmp_path / "evidence"))
    evidence_root.mkdir(parents=True, exist_ok=False)
    out = evidence_root / "catalog"
    assert build(*inputs, out, **approved)["eligible"] == 2
    archive = _make_archive(evidence_root, approved)
    _seed_users(out)
    settings = {
        "SITE_ENV": "staging", "DEMO_FIXTURES": "0", "COMMUNITY_DB": str(out / "index.sqlite"),
        "PROBLEM_RESEARCH_ACCESS": "campus", "PUBLIC_ORIGIN": ORIGIN,
        "SESSION_SECRET": "x" * 40, "PROBLEM_RESEARCH_ROLE_GUARD": "1", "PROBLEM_TRIAL_FULL_CATALOG": "1",
        "PROBLEM_TRIAL_MANIFEST": str(out / "manifest.json"),
        "PROBLEM_EDITORIAL_DB": str(out / "editorial.sqlite"),
        "PROBLEM_BODY_AUDIT_DB": str(out / "audit.sqlite"),
        "PROBLEM_TRIAL_RELEASE_SELECTION": str(out / "selection.json"),
        "PROBLEM_TRIAL_ARCHIVE": str(archive),
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    for name in ("PROBLEM_METADATA_DB", "PROBLEM_REVIEW_DB", "PROBLEM_VARIANT_AUDIT_DB",
                 "PROBLEM_CARD_AUDIT_DB", "PROBLEM_NUMERIC_AUDIT_DB", "PROBLEM_TITLE_AUDIT_DB"):
        monkeypatch.delenv(name, raising=False)

    import site_app.internal_archive as module
    positive_controls = []
    matrix = []
    with TestClient(importlib.reload(module).app, base_url=ORIGIN) as client:
        client.cookies.set("session", "member")
        form = {"csrf": "member", "intent": "d05-private-correction", "version": "1",
                "location": "第一段", "body": PRIVATE_CORRECTION, "source": "原文第一节"}
        submitted = client.post("/problems/a/correction", data=form, follow_redirects=False)
        assert submitted.status_code == 303, submitted.text
        receipt = submitted.headers["location"]
        assert PRIVATE_CORRECTION in client.get(receipt).text
        entries = _entries(receipt)
        for entry in entries:
            response = _request(client, entry, "member")
            assert response.status_code == entry["positive"], (entry["name"], response.status_code, response.text)
            positive_controls.append({**entry, "actor": "member", "actual_status": response.status_code})

        client.cookies.set("session", "revoked")
        revoked_positive = client.get("/api/v1/problems/a").status_code
        assert revoked_positive == 200
        with closing(sqlite3.connect(out / "index.sqlite")) as db, db:
            db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='revoked'")

        forbidden = [
            "Title a", "Title b", "Original statement a", "Original statement b",
            "找到 2 道题", "当前收录 2 道题", "Shared Paper", "Paper a", "Paper b",
            "shared.pdf", "source.tex", PRIVATE_CORRECTION,
        ]
        forbidden_bytes = [value.encode("utf-8") for value in forbidden] + [PDF, TEX.encode("utf-8")]
        for actor in ("anonymous", "unverified", "revoked", "closed"):
            client.cookies.clear()
            if actor != "anonymous":
                client.cookies.set("session", actor)
            for entry in entries:
                response = _request(client, entry, actor)
                expected = _expected_rejection(actor, entry)
                assert response.status_code == expected, (actor, entry["name"], response.status_code, response.text)
                no_store = "no-store" in response.headers.get("cache-control", "").lower()
                assert no_store, (actor, entry["name"], response.headers)
                leaked = [token.decode("utf-8", errors="replace") for token in forbidden_bytes if token in response.content]
                assert not leaked, (actor, entry["name"], leaked)
                matrix.append({**entry, "actor": actor, "expected_status": expected,
                               "actual_status": response.status_code, "no_store": no_store,
                               "forbidden_content_absent": not leaked})

    report = {
        "schema": "mathesis-s10-d05-access-matrix-v1",
        "status": "passed", "data_type": "explicitly_synthetic",
        "transport": "FastAPI TestClient local HTTP; no browser and no server",
        "positive_controls": positive_controls, "revoked_positive_control_status": revoked_positive,
        "actors": ["anonymous", "unverified", "revoked", "closed"],
        "closed_semantics": "users.closed=1 with stale session cookie",
        "entry_count_per_actor": len(entries), "negative_response_count": len(matrix),
        "matrix": matrix, "real_users_or_email": False, "complete_s10": False,
    }
    if os.environ.get("MATHESIS_D05_REPORT"):
        Path(os.environ["MATHESIS_D05_REPORT"]).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
