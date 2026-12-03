"""Isolated v6 TestClient acceptance for reply-gated content and moderation."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import reindex
from site_app.main import create_app

SECRET = "HFsecretUniqueToken"
ATTACHMENT = "hf-restricted-attachment"
SOURCE = f"公开内容 [replyview]{SECRET}[/replyview] 公开结束"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "hf-synthetic.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "hf-isolated-test-secret-not-production")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.row_factory = sqlite3.Row
            # Ensure that the reader has no previous reply or ownership in this topic.
            db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=105 AND author_id='user-b'")
            db.execute("UPDATE posts SET author_id='user-a',source_markdown=? WHERE topic_id=105 AND post_number=1", (SOURCE,))
            db.execute("INSERT INTO attachments (id,topic_id,post_number,name,media_type,content,state) "
                       "VALUES (?,105,1,'hf-private.txt','text/plain',X'68662D6279746573','published')", (ATTACHMENT,))
            reindex(db)
            # Simulate an old, unsafe search index; current content must still be rechecked.
            db.execute("UPDATE search_doc SET body=? WHERE doc_key='discussion:105'", (SECRET,))
            db.execute("UPDATE search_fts SET body=? WHERE doc_key='discussion:105'", (SECRET,))
        yield instance


def login(client, email):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    return {"Authorization": "Bearer " + response.json()["token"]}


def versions(client, number):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        topic = db.execute("SELECT version FROM topics WHERE id=105").fetchone()[0]
        post = db.execute("SELECT version FROM posts WHERE topic_id=105 AND post_number=?", (number,)).fetchone()[0]
    return topic, post


def test_pending_approval_withdrawal_and_restore(client):
    reader = login(client, "qiao.bei@outside.example")
    author = login(client, "lin.an@campus.example")
    staff = login(client, "s1@campus.example")
    guest = {}
    path = f"/api/v1/attachments/{ATTACHMENT}/content"

    quoted = client.post("/api/v1/discussions/101/replies", headers=author, json={
        "sourceMarkdown": "合成引用", "intentId": "hf-quote-secret-001",
        "quoteRef": {"topicId": 105, "postNumber": 1, "excerpt": SECRET},
    })
    assert quoted.status_code == 200, quoted.text
    quote_number = quoted.json()["postNumber"]

    def check(viewer, revealed):
        detail = client.get("/api/v1/discussions/105", headers=viewer)
        assert detail.status_code == 200
        assert "no-store" in detail.headers.get("cache-control", "")
        opening = next(p for p in detail.json()["posts"] if p["postNumber"] == 1)
        assert (SECRET in opening["sourceMarkdown"]) is revealed
        assert (SECRET in str(opening["blocks"])) is revealed
        assert (ATTACHMENT in str(opening["attachments"])) is revealed
        page = client.get("/discussions/105", headers=viewer)
        assert page.status_code == 200
        assert (SECRET in page.text) is revealed
        quote_page = client.get("/discussions/105/reply?postNumber=1", headers=viewer)
        if not revealed:
            assert SECRET not in quote_page.text
        content = client.get(path, headers=viewer)
        assert content.status_code == (200 if revealed else 404)
        if revealed:
            assert content.content == b"hf-bytes"
        other = client.get("/api/v1/discussions/101", headers=viewer)
        quote = next(p["quoteRef"] for p in other.json()["posts"] if p["postNumber"] == quote_number)
        assert (quote["excerpt"] == SECRET) is revealed
        search = client.get("/api/v1/search", headers=viewer, params={"q": SECRET, "scope": "discussion"})
        assert search.status_code == 200
        assert all(str(item["id"]) != "105" for item in search.json()["items"])
        assert SECRET not in str(search.json()["items"])

    for viewer in (guest, reader):
        check(viewer, False)
    for viewer in (author, staff):
        check(viewer, True)

    pending = client.post("/api/v1/discussions/105/replies", headers=reader, json={
        "sourceMarkdown": "合成待审回复", "intentId": "hf-pending-reply-001",
    })
    assert pending.status_code == 200, pending.text
    reply = pending.json()
    assert reply["state"] == "pending"
    check(reader, False)

    approve_path = f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/approve"
    decision = {"expectedPostVersion": reply["version"], "intentId": "hf-approve-reply-001", "reason": "合成测试通过"}
    assert client.post(approve_path, headers=reader, json=decision).status_code == 403
    approved = client.post(approve_path, headers=staff, json=decision)
    assert approved.status_code == 200, approved.text
    assert approved.json()["state"] == "published"
    check(reader, True)
    check(guest, False)

    topic_version, post_version = versions(client, reply["postNumber"])
    action_path = f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/actions"
    withdraw = {"action": "withdraw", "reason": "合成撤回", "expectedVersion": topic_version,
                "expectedPostVersion": post_version, "intentId": "hf-withdraw-reply-001"}
    assert client.post(action_path, headers=reader, json=withdraw).status_code == 403
    removed = client.post(action_path, headers=staff, json=withdraw)
    assert removed.status_code == 200, removed.text
    check(reader, False)
    check(guest, False)
    check(author, True)
    check(staff, True)

    restore = {"action": "restore", "reason": "合成恢复", "expectedVersion": removed.json()["version"],
               "expectedPostVersion": removed.json()["postVersion"], "intentId": "hf-restore-reply-001"}
    restored = client.post(action_path, headers=staff, json=restore)
    assert restored.status_code == 200, restored.text
    check(reader, True)
