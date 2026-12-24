"""S10 D06: synthetic 200-problem evidence locators and file boundaries."""
from __future__ import annotations

from contextlib import closing
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3

from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from site_app.trial_research_archive import document_ref
from test_trial_catalog_200 import APPROVED_UIDS, _extend_to_200, _group, _paper
from test_trial_catalog_selection import _batch_inputs


ORIGIN = "https://trial.example.invalid"
PDF_REPRESENTATIVES = 79
TEX_REPRESENTATIVES = 121
COMPARISONS = 18


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _pdf(token: str) -> bytes:
    return ("%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n% " + token + "\n%%EOF\n").encode("ascii")


def _tex(uid: str) -> bytes:
    return ("\\documentclass{article}\n"
            f"% D06-representative-{uid}-CONTENT\n\n"
            f"\\[x_{{{uid}}}=x_{{{uid}}}+1\\]\n"
            "\\end{document}\n").encode("utf-8")


def _make_archive(root: Path, approved) -> Path:
    """Build 200 representatives plus 18 comparisons, all explicitly synthetic."""
    archive = root / "paper-archive"
    papers = archive / "资料" / "论文"
    papers.mkdir(parents=True)
    with closing(sqlite3.connect(approved["archive"])) as source, closing(
            sqlite3.connect(archive / "题目档案.sqlite")) as db:
        source.row_factory = sqlite3.Row
        db.row_factory = sqlite3.Row
        db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE questions(
                uid TEXT PRIMARY KEY,seq INTEGER,original_card TEXT,title TEXT,field TEXT,topic TEXT,msc TEXT,
                source_status TEXT,edition TEXT,body_md TEXT,body_sha256 TEXT,paper_id TEXT,locator TEXT,
                source_statement TEXT,source_sha256 TEXT,release_version INTEGER,release_title TEXT,
                release_body TEXT,release_sha256 TEXT,details_json TEXT,
                FOREIGN KEY(paper_id) REFERENCES papers(paper_id));
            CREATE TABLE papers(paper_id TEXT PRIMARY KEY,title TEXT,authors TEXT,journal TEXT,year INTEGER,doi TEXT);
            CREATE TABLE documents(doc_id TEXT PRIMARY KEY,local_file TEXT UNIQUE,kind TEXT,sha256 TEXT);
            CREATE TABLE evidence(uid TEXT,doc_id TEXT,role TEXT,label TEXT,local_link TEXT,source_url TEXT,
                PRIMARY KEY(uid,doc_id),FOREIGN KEY(uid) REFERENCES questions(uid),
                FOREIGN KEY(doc_id) REFERENCES documents(doc_id));
            CREATE TABLE prerequisites(uid TEXT,skill TEXT,notes TEXT,PRIMARY KEY(uid,skill));
            CREATE TABLE findings(finding_id TEXT PRIMARY KEY,uid TEXT,severity TEXT,review_status TEXT,record_json TEXT);
        """)
        for group in range(20):
            paper = _paper(group)
            db.execute("INSERT INTO papers VALUES(?,?,?,?,?,?)",
                       (f"paper-{group:02d}", paper["title"], "D06 Synthetic Reader",
                        "Synthetic Journal", 2000 + group, paper["doi"]))
        for index, uid in enumerate(APPROVED_UIDS):
            row = source.execute("SELECT * FROM questions WHERE uid=?", (uid,)).fetchone()
            group = _group(uid)
            kind = "PDF" if index < PDF_REPRESENTATIVES else "TeX"
            doc_id = "representative-" + uid
            local_file = f"资料/论文/{doc_id}.{kind.lower()}"
            content = _pdf(f"D06-{doc_id}-CONTENT") if kind == "PDF" else _tex(uid)
            page = index % 7 + 2 if kind == "PDF" else None
            locator = f"§1，PDF {page}" if kind == "PDF" else "论文源码第 2–4 行"
            (archive / PurePosixPath(local_file)).write_bytes(content)
            db.execute("""INSERT INTO questions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                uid, index + 1, row["original_card"], row["release_title"], "合成领域", "合成专题",
                group["code"], "论文发表时开放", "D06合成阅读稿", row["release_body"],
                _digest(row["release_body"].encode("utf-8")), f"paper-{group['group']:02d}", locator,
                row["source_statement"], row["source_sha256"], row["release_version"], row["release_title"],
                row["release_body"], row["release_sha256"], "{}"))
            db.execute("INSERT INTO documents VALUES(?,?,?,?)", (doc_id, local_file, kind, _digest(content)))
            db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?)", (
                uid, doc_id, "代表原文", "D06 Representative " + uid,
                local_file + (f"#page={page}" if page else ""), "https://example.invalid/d06/" + uid))
            db.execute("INSERT INTO prerequisites VALUES(?,?,?)", (uid, "合成先修", "D06合成阅读建议"))
            if index < COMPARISONS:
                comparison_id = f"comparison-{index:02d}"
                comparison_file = f"资料/论文/{comparison_id}.pdf"
                comparison = _pdf(f"D06-{comparison_id}-CONTENT")
                (archive / PurePosixPath(comparison_file)).write_bytes(comparison)
                db.execute("INSERT INTO documents VALUES(?,?,?,?)",
                           (comparison_id, comparison_file, "PDF", _digest(comparison)))
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?)", (
                    uid, comparison_id, "对照文献", f"D06 Comparison {index:02d}", comparison_file,
                    f"https://example.invalid/d06/comparison-{index:02d}"))
        db.commit()
    return archive


def _expectations(archive: Path):
    with closing(sqlite3.connect(archive / "题目档案.sqlite")) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT e.uid,e.doc_id,e.role,e.label,e.local_link,d.local_file,d.kind,d.sha256,q.locator
            FROM evidence e JOIN documents d USING(doc_id) JOIN questions q ON q.uid=e.uid
            ORDER BY CASE e.role WHEN '代表原文' THEN 0 ELSE 1 END,e.uid,e.doc_id
        """).fetchall()
    expected = []
    for row in rows:
        item = dict(row)
        item["content"] = (archive / PurePosixPath(item["local_file"])).read_bytes()
        item["page"] = None
        item["line_start"] = item["line_end"] = None
        if item["kind"] == "PDF":
            fragment = item["local_link"].partition("#")[2]
            item["page"] = int(fragment.removeprefix("page=")) if fragment else 1
        else:
            item["line_start"], item["line_end"] = 2, 4
        expected.append(item)
    assert len(expected) == 218
    assert sum(item["role"] == "代表原文" for item in expected) == 200
    assert sum(item["role"] == "对照文献" for item in expected) == COMPARISONS
    assert sum(item["kind"] == "PDF" and item["role"] == "代表原文" for item in expected) == PDF_REPRESENTATIVES
    assert sum(item["kind"] == "TeX" for item in expected) == TEX_REPRESENTATIVES
    return expected


def _seed_users(catalog: Path):
    with closing(sqlite3.connect(catalog / "index.sqlite")) as db, db:
        for actor in ("member", "revoked"):
            db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                           campus_eligible,email_verified,closed,roles) VALUES(?,?,?,?,?,1,1,0,'[]')""",
                       (actor, actor, actor + "@example.invalid", "x", "D06" + actor))
            db.execute("INSERT INTO sessions VALUES(?,?,1,?,?)",
                       (actor, actor, actor, "2999-01-01T00:00:00Z"))


def _paths(uid: str, doc_id: str):
    page = f"/problems/{uid}/evidence/{document_ref(doc_id)}"
    return {
        "page": page,
        "content": page + "/content",
        "access": f"/api/v1/problems/{uid}/evidence/{document_ref(doc_id)}/access",
    }


def _assert_private(response):
    assert "no-store" in response.headers.get("cache-control", "").lower()


def _assert_not_exposed(response, item):
    token = f"D06-{item['doc_id']}-CONTENT".encode("ascii")
    assert token not in response.content
    assert PurePosixPath(item["local_file"]).name.encode("ascii") not in response.content
    assert item["label"].encode("utf-8") not in response.content


def test_d06_reads_218_bound_evidence_records_and_closes_file_boundaries(tmp_path, monkeypatch):
    inputs = _extend_to_200(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1], uids=APPROVED_UIDS)
    root = Path(os.environ.get("MATHESIS_D06_ROOT", tmp_path / "evidence"))
    root.mkdir(parents=True, exist_ok=False)
    catalog = root / "catalog"
    assert build(*inputs, catalog, **approved) == {"eligible": 200, "retained_in_research_archive": 2}
    archive = _make_archive(root, approved)
    expected = _expectations(archive)
    _seed_users(catalog)
    settings = {
        "SITE_ENV": "staging", "DEMO_FIXTURES": "0", "COMMUNITY_DB": str(catalog / "index.sqlite"),
        "PROBLEM_RESEARCH_ACCESS": "campus", "PUBLIC_ORIGIN": ORIGIN,
        "SESSION_SECRET": "x" * 40, "PROBLEM_RESEARCH_ROLE_GUARD": "1", "PROBLEM_TRIAL_FULL_CATALOG": "1",
        "PROBLEM_TRIAL_MANIFEST": str(catalog / "manifest.json"),
        "PROBLEM_EDITORIAL_DB": str(catalog / "editorial.sqlite"),
        "PROBLEM_BODY_AUDIT_DB": str(catalog / "audit.sqlite"),
        "PROBLEM_TRIAL_RELEASE_SELECTION": str(catalog / "selection.json"),
        "PROBLEM_TRIAL_ARCHIVE": str(archive),
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    for name in ("PROBLEM_METADATA_DB", "PROBLEM_REVIEW_DB", "PROBLEM_VARIANT_AUDIT_DB",
                 "PROBLEM_CARD_AUDIT_DB", "PROBLEM_NUMERIC_AUDIT_DB", "PROBLEM_TITLE_AUDIT_DB"):
        monkeypatch.delenv(name, raising=False)

    import site_app.internal_archive as module
    application = importlib.reload(module).app
    route_paths = sorted({getattr(route, "path", "") for route in application.routes})
    details = []
    positives = []
    cross_problem = []
    malformed = []
    stale_url_positives = []
    stale_url_denials = []
    path_escapes = []
    with TestClient(application, base_url=ORIGIN) as client:
        client.cookies.set("session", "member")
        for uid in APPROVED_UIDS:
            response = client.get(f"/problems/{uid}")
            assert response.status_code == 200
            _assert_private(response)
            own = [item for item in expected if item["uid"] == uid]
            for item in own:
                assert _paths(uid, item["doc_id"])["page"] in response.text
            details.append({"uid": uid, "status": response.status_code, "evidence_count": len(own)})

        for item in expected:
            uid, doc_id = item["uid"], item["doc_id"]
            paths = _paths(uid, doc_id)
            page = client.get(paths["page"])
            assert page.status_code == 200, (uid, doc_id, page.text)
            _assert_private(page)
            if item["kind"] == "PDF":
                assert f'data-pdf-initial-page="{item["page"]}"' in page.text
                if item["role"] == "代表原文":
                    assert f'已核目标页：PDF 第 {item["page"]} 页' in page.text
                else:
                    assert item["local_link"] == item["local_file"]
                    assert "未记录已核目标页" in page.text
            else:
                assert '<li value="2" aria-current="location">' in page.text
                assert '<li value="4" aria-current="location">' in page.text
                assert "TeX 第 2–4 行" in client.get(f"/problems/{uid}").text
            content = client.get(paths["content"])
            assert content.status_code == 200 and content.content == item["content"]
            assert _digest(content.content) == item["sha256"]
            _assert_private(content)
            assert content.headers["x-content-type-options"] == "nosniff"
            assert content.headers["cross-origin-resource-policy"] == "same-origin"
            access = client.get(paths["access"])
            assert access.status_code == 204 and access.content == b""
            _assert_private(access)
            positives.append({
                "uid": uid, "doc_id": doc_id, "role": item["role"], "kind": item["kind"],
                "local_file": item["local_file"], "sha256": item["sha256"], "actual_sha256": _digest(content.content),
                "bytes": len(content.content), "page": item["page"],
                "line_start": item["line_start"], "line_end": item["line_end"],
                "page_status": page.status_code, "content_status": content.status_code,
                "access_status": access.status_code, "no_store": True,
            })

        for index, item in enumerate(expected):
            wrong_uid = APPROVED_UIDS[(APPROVED_UIDS.index(item["uid"]) + 1) % len(APPROVED_UIDS)]
            assert wrong_uid != item["uid"]
            paths = _paths(wrong_uid, item["doc_id"])
            statuses = {}
            for kind, path in paths.items():
                response = client.get(path)
                assert response.status_code == 404, (wrong_uid, item["doc_id"], kind, response.status_code)
                _assert_private(response)
                _assert_not_exposed(response, item)
                statuses[kind] = response.status_code
            cross_problem.append({"owner_uid": item["uid"], "requested_uid": wrong_uid,
                                  "doc_id": item["doc_id"], "statuses": statuses,
                                  "content_absent": True})

        bad_references = [
            "not*a*reference", document_ref("unknown-d06"), document_ref("../outside.pdf"),
            document_ref("/absolute/outside.pdf"), document_ref("..\\outside.pdf"), document_ref(".."),
        ]
        for reference in bad_references:
            paths = {"page": f"/problems/a/evidence/{reference}",
                     "content": f"/problems/a/evidence/{reference}/content",
                     "access": f"/api/v1/problems/a/evidence/{reference}/access"}
            statuses = {}
            for kind, path in paths.items():
                response = client.get(path)
                assert response.status_code == 404 and b"outside.pdf" not in response.content
                _assert_private(response)
                statuses[kind] = response.status_code
            malformed.append({"reference": reference, "statuses": statuses, "content_absent": True})

        samples = [expected[0], next(item for item in expected if item["kind"] == "TeX"),
                   next(item for item in expected if item["role"] == "对照文献")]
        client.cookies.set("session", "revoked")
        for item in samples:
            for kind, path in _paths(item["uid"], item["doc_id"]).items():
                response = client.get(path)
                assert response.status_code == (204 if kind == "access" else 200)
                stale_url_positives.append({"doc_id": item["doc_id"], "kind": kind, "status": response.status_code})
        with closing(sqlite3.connect(catalog / "index.sqlite")) as db, db:
            db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='revoked'")
        for actor in ("anonymous", "revoked"):
            client.cookies.clear()
            if actor == "revoked":
                client.cookies.set("session", "revoked")
            for item in samples:
                for kind, path in _paths(item["uid"], item["doc_id"]).items():
                    response = client.get(path, follow_redirects=False)
                    expected_status = (401 if kind == "access" else 303) if actor == "anonymous" else 403
                    assert response.status_code == expected_status, (actor, item["doc_id"], kind, response.status_code)
                    _assert_private(response)
                    _assert_not_exposed(response, item)
                    stale_url_denials.append({"actor": actor, "uid": item["uid"], "doc_id": item["doc_id"],
                                              "kind": kind, "status": response.status_code,
                                              "no_store": True, "content_absent": True})

        client.cookies.clear()
        client.cookies.set("session", "member")
        outside = archive / "资料" / "outside.pdf"
        outside_content = _pdf("D06-escape-probe-CONTENT")
        outside.write_bytes(outside_content)
        with closing(sqlite3.connect(archive / "题目档案.sqlite")) as db, db:
            db.execute("INSERT INTO documents VALUES('escape-probe','placeholder','PDF',?)",
                       (_digest(outside_content),))
            db.execute("""INSERT INTO evidence VALUES('a','escape-probe','代表原文',
                           'D06 Escape Probe','placeholder#page=2','https://example.invalid/d06/escape')""")
            for local_file in ("../outside.pdf", str(outside), "..\\outside.pdf"):
                db.execute("UPDATE documents SET local_file=? WHERE doc_id='escape-probe'", (local_file,))
                db.execute("UPDATE evidence SET local_link=? WHERE doc_id='escape-probe'", (local_file + "#page=2",))
                db.commit()  # The web route reads through a separate SQLite connection.
                paths = _paths("a", "escape-probe")
                page = client.get(paths["page"])
                assert page.status_code == 200 and "原文文件暂不可用或未通过完整性核对" in page.text
                content = client.get(paths["content"])
                access = client.get(paths["access"])
                assert content.status_code == access.status_code == 404
                statuses = {"page": page.status_code, "content": content.status_code, "access": access.status_code}
                for response in (page, content, access):
                    _assert_private(response)
                    assert outside_content not in response.content and b"outside.pdf" not in response.content
                    assert str(archive).encode("utf-8") not in response.content
                path_escapes.append({"local_file": local_file, "statuses": statuses,
                                     "unavailable_fallback": True, "content_absent": True})

    report = {
        "schema": "mathesis-s10-d06-evidence-matrix-v1", "status": "passed",
        "data_type": "explicitly_synthetic", "transport": "FastAPI TestClient local HTTP; no browser and no server",
        "approved_count": len(APPROVED_UIDS), "approved_uids": sorted(APPROVED_UIDS),
        "problem_details": details, "representative_count": 200, "comparison_count": COMPARISONS,
        "pdf_representative_count": PDF_REPRESENTATIVES, "tex_representative_count": TEX_REPRESENTATIVES,
        "positive_evidence": positives, "positive_response_count": len(positives) * 3,
        "cross_problem": cross_problem, "cross_problem_response_count": len(cross_problem) * 3,
        "malformed_or_unknown_references": malformed,
        "stale_url_positive_controls": stale_url_positives, "stale_url_denials": stale_url_denials,
        "path_escapes": path_escapes,
        "offline_protocol": {
            "route_paths_containing_offline": [path for path in route_paths if "offline" in path.lower()],
            "custom_protocol_tested": False, "bypass_claimed": False,
            "stale_web_urls_rechecked_after_revocation": True,
            "note": "No custom offline protocol is invented or claimed; only actual registered web routes are exercised.",
        },
        "real_200_problem_ingestion": False, "real_browser": False,
        "complete_s10": False, "complete_mathesis_goal": False,
    }
    if os.environ.get("MATHESIS_D06_REPORT"):
        Path(os.environ["MATHESIS_D06_REPORT"]).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
