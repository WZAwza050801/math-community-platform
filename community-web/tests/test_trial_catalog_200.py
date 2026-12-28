"""S10 D04: traverse an explicitly synthetic 200-problem approved catalog."""
from __future__ import annotations

from contextlib import closing
import html
import importlib
import json
import os
from pathlib import Path
import re
import sqlite3

from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from site_app.campus_trial_access import validate
from test_campus_trial_build import digest
from test_trial_catalog_selection import _batch_inputs, _source_inputs


SYNTHETIC_UIDS = tuple(f"s{number:03d}" for number in range(198))
APPROVED_UIDS = ("a", "b", *SYNTHETIC_UIDS)
UNAPPROVED_UIDS = ("r", "x")
OFFSETS = (0, 30, 60, 90, 120, 150, 180)


def _group(uid):
    number = APPROVED_UIDS.index(uid)
    return {
        "group": number // 10,
        "year": 2000 + number // 10,
        "code": "49Q10" if (number // 10) % 2 == 0 else "42B20",
    }


def _paper(group):
    return {
        "title": f"D04 Synthetic Paper {group:02d}",
        "arxiv": f"2601.{group + 1:05d}",
        "doi": f"10.0000/d04-{group:02d}",
    }


def _extend_to_200(tmp_path):
    """Reuse the approved S02 fixtures without changing their existing cases."""
    inputs = _source_inputs(tmp_path)
    index, editorial, audit, metadata = inputs
    with closing(sqlite3.connect(index)) as db, db:
        for uid in SYNTHETIC_UIDS:
            group = _group(uid)
            statement = f"Original statement {uid}; unique synthetic source token {uid}."
            db.execute("INSERT INTO problems VALUES (?,?,?,'','pending_verification','overall',NULL,'[]')",
                       (uid, uid, statement))
            db.execute("INSERT INTO research_meta(uid,review_state,rep_card) VALUES (?,'draft',?)",
                       (uid, "card-" + uid))
            db.execute("INSERT INTO sources VALUES (?,?,?,?,?)",
                       ("source-" + uid, uid, "synthetic-d04", "",
                        "https://example.invalid/d04/" + uid))
            db.execute("INSERT INTO research_cards VALUES (?,?,?,?,?,?)",
                       ("card-" + uid, uid, statement, _paper(group["group"])["title"],
                        "https://example.invalid/d04/paper-" + uid, str(group["year"])))
            db.execute("INSERT INTO problem_aliases VALUES (?,?)", ("old-" + uid, uid))
            db.execute("INSERT INTO cards VALUES (?,?,NULL)", ("isolated-" + uid, uid))
            db.execute("INSERT INTO research_macro_candidates VALUES (?)", (uid,))
        for uid in APPROVED_UIDS:
            group = _group(uid)
            statement = f"Original statement {uid}; unique synthetic source token {uid}."
            db.execute("UPDATE problems SET statement=? WHERE problem_uid=?", (statement, uid))
            db.execute("""UPDATE research_cards SET statement=?,source_title=?,source_url=?,source_year=?
                          WHERE id=? AND canonical_uid=?""",
                       (statement, _paper(group["group"])["title"],
                        "https://example.invalid/d04/paper-" + uid, str(group["year"]),
                        "card-" + uid, uid))
    with closing(sqlite3.connect(editorial)) as db, db:
        for uid in APPROVED_UIDS:
            statement = f"Original statement {uid}; unique synthetic source token {uid}."
            draft = ("### 陈述\n" + f"数学内容 {uid} " * 12 +
                     f"\n### 背景\n合成说明 {uid}；关键词 d04key{_group(uid)['group']:02d}。")
            title = f"D04 Synthetic Title {uid} d04key{_group(uid)['group']:02d} unique-{uid}"
            values = (digest(statement), digest(statement), title, draft, uid)
            if uid in SYNTHETIC_UIDS:
                db.execute("INSERT INTO editorial VALUES (?,?,?,?,?,'pending_review','',1,1)",
                           (uid, *values[:4]))
                db.execute("INSERT INTO editorial_machine_review VALUES (?,1,'ok')", (uid,))
            else:
                db.execute("""UPDATE editorial SET source_hash=?,draft_source_hash=?,title=?,markdown=?
                              WHERE uid=?""", values)
    with closing(sqlite3.connect(audit)) as db, db:
        for uid in APPROVED_UIDS:
            statement = f"Original statement {uid}; unique synthetic source token {uid}."
            draft = ("### 陈述\n" + f"数学内容 {uid} " * 12 +
                     f"\n### 背景\n合成说明 {uid}；关键词 d04key{_group(uid)['group']:02d}。")
            if uid in SYNTHETIC_UIDS:
                db.execute("INSERT INTO body_math_scan VALUES (?,?,?,1,0,0)",
                           (uid, digest(statement), digest(draft)))
                db.execute("INSERT INTO body_math_hints VALUES (?)", (uid,))
            else:
                db.execute("UPDATE body_math_scan SET source_hash=?,draft_sha256=? WHERE uid=?",
                           (digest(statement), digest(draft), uid))
    with closing(sqlite3.connect(metadata)) as db, db:
        for uid in ("a", "b"):
            old_arxiv = db.execute("SELECT arxiv_id FROM problems WHERE id=? AND canonical_uid=?",
                                   ("card-" + uid, uid)).fetchone()[0]
            db.execute("DELETE FROM papers WHERE arxiv_id=?", (old_arxiv,))
        for group in range(20):
            paper = _paper(group)
            db.execute("INSERT INTO papers VALUES (?,?,?,?)",
                       (paper["arxiv"], paper["title"], paper["doi"], 2000 + group))
        for uid in APPROVED_UIDS:
            group = _group(uid)
            paper = _paper(group["group"])
            statement = f"Original statement {uid}; unique synthetic source token {uid}."
            if uid in SYNTHETIC_UIDS:
                db.execute("INSERT INTO canonical_problem VALUES (?,?,'[]')", (uid, group["code"]))
                db.execute("INSERT INTO problems VALUES (?,?,?,'[]',?,?)",
                           ("card-" + uid, uid, group["code"], paper["arxiv"], group["year"]))
                db.execute("INSERT INTO source_statement_hash VALUES (?,?,?)",
                           (uid, "card-" + uid, digest(statement)))
                db.execute("INSERT INTO card_statement_hash VALUES (?,?,?)",
                           ("card-" + uid, uid, digest(statement)))
            else:
                db.execute("UPDATE canonical_problem SET msc_primary=?,msc_secondary='[]' WHERE canonical_uid=?",
                           (group["code"], uid))
                db.execute("""UPDATE problems SET msc_primary=?,msc_secondary_json='[]',arxiv_id=?,pub_year=?
                              WHERE id=? AND canonical_uid=?""",
                           (group["code"], paper["arxiv"], group["year"], "card-" + uid, uid))
                db.execute("UPDATE source_statement_hash SET sha256=? WHERE canonical_uid=? AND card_id=?",
                           (digest(statement), uid, "card-" + uid))
                db.execute("UPDATE card_statement_hash SET sha256=? WHERE canonical_uid=? AND card_id=?",
                           (digest(statement), uid, "card-" + uid))
    return inputs


def _page_uids(response):
    pairs = re.findall(
        r'<span class="problem-list-id">([^<]+)</span>\s*'
        r'<a href="/problems/([^"]+)"[^>]*>.*?</a>', response.text, flags=re.DOTALL)
    assert all(html.unescape(uid) == href for uid, href in pairs)
    return [html.unescape(uid) for uid, _ in pairs]


def _independent_filter(connection, group):
    params = {
        "q": f"d04key{group:02d}",
        "paper": _paper(group)["title"],
        "year_from": str(2000 + group),
        "year_to": str(2000 + group),
        "direction": _group(APPROVED_UIDS[group * 10])["code"].lower(),
    }
    rows = connection.execute("""
        SELECT r.uid FROM trial_releases r
        WHERE EXISTS (
            SELECT 1 FROM trial_catalog_papers p
            WHERE p.uid=r.uid AND p.title=? AND p.year>=? AND p.year<=?)
          AND EXISTS (
            SELECT 1 FROM trial_catalog_directions d
            WHERE d.uid=r.uid AND d.code=?)
          AND (r.uid LIKE ? OR EXISTS (
            SELECT 1 FROM search_doc s
            WHERE s.doc_key='problem:'||r.uid
              AND (instr(s.normalized_title,?)>0 OR instr(s.body,?)>0)))
        ORDER BY r.uid
    """, (params["paper"], 2000 + group, 2000 + group,
          params["direction"], "%" + params["q"] + "%", params["q"], params["q"])).fetchall()
    return params, [row[0] for row in rows]


def test_d04_traverses_200_unique_uids_and_reconciles_combined_filters(tmp_path, monkeypatch):
    inputs = _extend_to_200(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1], uids=APPROVED_UIDS)
    out = Path(os.environ["MATHESIS_D04_CATALOG"]) if os.environ.get("MATHESIS_D04_CATALOG") else tmp_path / "catalog"
    assert build(*inputs, out, **approved) == {"eligible": 200, "retained_in_research_archive": 2}
    selected = frozenset(APPROVED_UIDS)
    assert validate(out / "index.sqlite", out / "editorial.sqlite", out / "audit.sqlite",
                    out / "manifest.json", full_catalog=True) == selected
    assert set(json.loads((out / "selection.json").read_text(encoding="utf-8"))) == selected

    with closing(sqlite3.connect(out / "index.sqlite")) as db, db:
        assert db.execute("SELECT count(*) FROM users").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                      VALUES('d04-reader','d04-reader','d04@example.invalid','x','D04合成试读者',1)""")
        db.execute("""INSERT INTO sessions VALUES
                      ('d04-reader','d04-reader',1,'d04-reader','2999-01-01T00:00:00Z')""")

    settings = {
        "SITE_ENV": "staging", "DEMO_FIXTURES": "0", "COMMUNITY_DB": str(out / "index.sqlite"),
        "PROBLEM_RESEARCH_ACCESS": "campus", "PUBLIC_ORIGIN": "https://trial.example.invalid",
        "SESSION_SECRET": "x" * 40, "PROBLEM_RESEARCH_ROLE_GUARD": "1", "PROBLEM_TRIAL_FULL_CATALOG": "1",
        "PROBLEM_TRIAL_MANIFEST": str(out / "manifest.json"),
        "PROBLEM_EDITORIAL_DB": str(out / "editorial.sqlite"),
        "PROBLEM_BODY_AUDIT_DB": str(out / "audit.sqlite"),
        "PROBLEM_TRIAL_RELEASE_SELECTION": str(out / "selection.json"),
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    for name in ("PROBLEM_METADATA_DB", "PROBLEM_REVIEW_DB", "PROBLEM_VARIANT_AUDIT_DB",
                 "PROBLEM_CARD_AUDIT_DB", "PROBLEM_NUMERIC_AUDIT_DB", "PROBLEM_TITLE_AUDIT_DB"):
        monkeypatch.delenv(name, raising=False)

    import site_app.internal_archive as module
    page_counts = []
    traversed = []
    filter_checks = []
    unknown_uid = "d04-unknown-neighbor"
    unknown_statuses = {}
    with TestClient(importlib.reload(module).app, base_url=settings["PUBLIC_ORIGIN"]) as client:
        client.cookies.set("session", "d04-reader")
        for offset in OFFSETS:
            response = client.get("/problems", params={"offset": offset})
            assert response.status_code == 200
            assert "找到 200 道题" in response.text
            uids = _page_uids(response)
            page_counts.append(len(uids))
            traversed.extend(uids)
        assert page_counts == [30, 30, 30, 30, 30, 30, 20]
        assert traversed == sorted(APPROVED_UIDS)
        assert len(traversed) == len(set(traversed)) == 200
        assert not selected.intersection(UNAPPROVED_UIDS)
        assert all(f'href="/problems/{uid}"' not in "".join(
            client.get("/problems", params={"offset": offset}).text for offset in OFFSETS)
            for uid in UNAPPROVED_UIDS)

        beyond = client.get("/problems", params={"offset": 210})
        assert beyond.status_code == 200 and "找到 200 道题" in beyond.text
        assert _page_uids(beyond) == [] and "这一页没有符合条件的题目。" in beyond.text
        assert "上一页" in beyond.text and "下一页" not in beyond.text

        with closing(sqlite3.connect(out / "index.sqlite")) as db:
            for group in (0, 7, 19):
                params, expected_uids = _independent_filter(db, group)
                assert len(expected_uids) == 10
                response = client.get("/problems", params=params)
                assert response.status_code == 200
                assert f"找到 {len(expected_uids)} 道题" in response.text
                actual_uids = _page_uids(response)
                assert actual_uids == expected_uids
                filter_checks.append({"group": group, "params": params,
                                      "expected_count": len(expected_uids),
                                      "expected_uids": expected_uids, "actual_uids": actual_uids})

        forbidden = [f"D04 Synthetic Title {uid}" for uid in APPROVED_UIDS]
        forbidden += [f"Original statement {uid}" for uid in (*APPROVED_UIDS, *UNAPPROVED_UIDS)]
        forbidden += [f"Title {uid}" for uid in UNAPPROVED_UIDS]
        for kind, path in (("detail", f"/problems/{unknown_uid}"),
                           ("api", f"/api/v1/problems/{unknown_uid}")):
            response = client.get(path)
            assert response.status_code == 404
            assert all(text not in response.text for text in forbidden)
            unknown_statuses[kind] = response.status_code

    report = {
        "schema": "mathesis-s10-d04-synthetic-catalog-v1",
        "status": "passed",
        "data_type": "explicitly_synthetic",
        "transport": "FastAPI TestClient local HTTP; no browser and no server",
        "approved_count": len(APPROVED_UIDS),
        "approved_uids": sorted(APPROVED_UIDS),
        "unapproved_uids_absent": list(UNAPPROVED_UIDS),
        "offsets": list(OFFSETS),
        "page_counts": page_counts,
        "traversed_count": len(traversed),
        "traversed_uids": traversed,
        "beyond_last_offset": 210,
        "beyond_last_count": 0,
        "beyond_last_total": 200,
        "filter_checks": filter_checks,
        "unknown_uid": unknown_uid,
        "unknown_statuses": unknown_statuses,
        "unknown_neighbor_content_absent": True,
        "real_200_problem_ingestion": False,
        "complete_s10": False,
    }
    if os.environ.get("MATHESIS_D04_REPORT"):
        Path(os.environ["MATHESIS_D04_REPORT"]).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
