"""Synthetic backup-before-moderation experiment; never authorizes a rollback."""

from contextlib import closing
import sqlite3

import pytest
from fastapi.testclient import TestClient
from site_app.config import Settings
from site_app.db import reindex_topic
from site_app.main import create_app

MARKER = "HHREVOKEuniqueTOKEN"
TITLE = "HHTOPICuniqueTITLE"
FILE_ID = "hh-fixture-file"


def settings(path, fixtures):
    return Settings("test", path, fixtures, "hh-synthetic-secret-not-production",
                    "http://127.0.0.1:8000")


def backup(source, target):
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)


def login(client, email):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    return {"Authorization": "Bearer " + response.json()["token"]}


def inspect(client, quote_number):
    client.cookies.clear()
    target = client.get("/api/v1/discussions/102?postNumber=3")
    html = client.get("/discussions/102?postNumber=3")
    attachment = client.get(f"/api/v1/attachments/{FILE_ID}/content")
    quote_response = client.get(f"/api/v1/discussions/101?postNumber={quote_number}")
    assert quote_response.status_code == 200
    quote = next(post for post in quote_response.json()["posts"] if post["postNumber"] == quote_number)["quoteRef"]
    search = client.get("/api/v1/search", params={"q": TITLE, "scope": "discussion"})
    assert search.status_code == 200
    return {
        "target_status": target.status_code,
        "target_state": target.json().get("targetState") if target.status_code == 200 else None,
        "api_marker": MARKER in target.text,
        "html_marker": MARKER in html.text,
        "quote_excerpt": quote["excerpt"],
        "attachment_status": attachment.status_code,
        "search_topic": any(str(item["id"]) == "102" for item in search.json()["items"]),
    }


@pytest.mark.parametrize("withdraw_kind", ["floor", "topic"])
def test_snapshot_reexposes_actual_post_snapshot_withdrawal(tmp_path, withdraw_kind):
    live, snapshot, restored = (tmp_path / name for name in ("live.sqlite", "snapshot.sqlite", "restored.sqlite"))
    with TestClient(create_app(settings(live, True))) as source:
        with sqlite3.connect(live) as db:
            db.row_factory = sqlite3.Row
            assert db.execute("UPDATE topics SET title=? WHERE id=102", (TITLE,)).rowcount == 1
            assert db.execute("UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=3", (MARKER,)).rowcount == 1
            db.execute(
                "INSERT INTO attachments (id,topic_id,post_number,name,media_type,content,state) "
                "VALUES (?,102,3,'synthetic.txt','text/plain',X'4848','published')", (FILE_ID,)
            )
            reindex_topic(db, 102)

        author = login(source, "lin.an@campus.example")
        staff = login(source, "s1@campus.example")
        quote = source.post("/api/v1/discussions/101/replies", headers=author, json={
            "sourceMarkdown": "合成跨主题引用",
            "quoteRef": {"topicId": 102, "postNumber": 3, "excerpt": MARKER},
            "intentId": "hh-before-snapshot-quote",
        })
        assert quote.status_code == 200, quote.text
        quote_number = quote.json()["postNumber"]
        initial = inspect(source, quote_number)
        assert initial == {
            "target_status": 200, "target_state": "visible", "api_marker": True, "html_marker": True,
            "quote_excerpt": MARKER, "attachment_status": 200, "search_topic": True,
        }
        backup(live, snapshot)
        with sqlite3.connect(live) as db:
            topic_version = db.execute("SELECT version FROM topics WHERE id=102").fetchone()[0]
            post_version = db.execute("SELECT version FROM posts WHERE topic_id=102 AND post_number=3").fetchone()[0]
        if withdraw_kind == "floor":
            endpoint = "/api/v1/staff/discussions/102/posts/3/actions"
            action = {"action": "withdraw", "reason": "合成撤楼", "expectedVersion": topic_version,
                      "expectedPostVersion": post_version, "intentId": "hh-withdraw-floor"}
        else:
            endpoint = "/api/v1/staff/discussions/102/actions"
            action = {"action": "withdraw_topic", "reason": "合成撤主题", "expectedVersion": topic_version,
                      "intentId": "hh-withdraw-topic"}
        response = source.post(endpoint, headers=staff, json=action)
        assert response.status_code == 200, response.text
        current = inspect(source, quote_number)
        assert not current["api_marker"] and not current["html_marker"]
        assert current["quote_excerpt"] is None and current["attachment_status"] == 404
        if withdraw_kind == "floor":
            assert current["target_status"] == 200 and current["target_state"] == "withdrawn"
            assert current["search_topic"]
        else:
            assert current["target_status"] == 404 and not current["search_topic"]

        later = source.post("/api/v1/discussions/101/replies", headers=author, json={
            "sourceMarkdown": "快照后合成回复", "intentId": "hh-after-snapshot-reply",
        })
        assert later.status_code == 200, later.text
        later_number = later.json()["postNumber"]
        backup(snapshot, restored)
        with sqlite3.connect(restored.as_uri() + "?mode=ro", uri=True) as check:
            assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert check.execute(
                "SELECT 1 FROM posts WHERE topic_id=101 AND post_number=?", (later_number,)
            ).fetchone() is None
        with TestClient(create_app(settings(restored, False))) as recovered:
            assert inspect(recovered, quote_number) == initial

        # The comparison identifies this example only; no equality can authorize service.
        with sqlite3.connect(live.as_uri() + "?mode=ro", uri=True) as current_db:
            with sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True) as snapshot_db:
                sql = ("SELECT t.state,t.visibility,p.state,p.version FROM topics t JOIN posts p ON p.topic_id=t.id "
                       "WHERE t.id=102 AND p.post_number=3")
                assert current_db.execute(sql).fetchone() != snapshot_db.execute(sql).fetchone()
