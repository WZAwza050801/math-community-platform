"""Mixed topic lifecycle using v6 APIs and a temporary synthetic database."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "mixed-hm.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "hm-synthetic-test-only")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE communities SET topic_premod=1,reply_premod=1 WHERE id='nt'")
        yield instance


def login(client, email):
    result = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
    assert result.status_code == 200, result.text
    client.cookies.clear()
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_mixed_topic_review_quote_notification_withdraw_restore(client, monkeypatch):
    author = login(client, "lin.an@campus.example")
    reader = login(client, "qiao.bei@outside.example")
    staff = login(client, "s1@campus.example")
    upload = client.post(
        "/api/v1/me/file-drafts/hm-upload-tex-001",
        params={"name": "synthetic-proof.tex"},
        headers={**author, "Content-Type": "application/octet-stream"},
        content=b"synthetic proof: x^2+y^2=z^2\n",
    )
    assert upload.status_code == 200, upload.text
    attachment = upload.json()["attachmentId"]
    file_path = f"/api/v1/attachments/{attachment}/content"
    source = "合成中文推导 \\(x^2+y^2=z^2\\) :emoji[compass-cat-wave]:"
    payload = {
        "communityId": "number-theory",
        "title": "合成混排治理验收",
        "sourceMarkdown": source,
        "topicKind": "proof_attempt",
        "attachmentIds": [attachment],
        "intentId": "hm-mixed-topic-001",
    }
    created = client.post("/api/v1/discussions", headers=author, json=payload)
    assert created.status_code == 200, created.text
    topic = created.json()["topicId"]
    assert created.json()["state"] == "pending"
    assert client.post("/api/v1/discussions", headers=author, json=payload).json() == created.json()
    assert client.get(f"/api/v1/discussions/{topic}").status_code == 404
    assert client.get(file_path).status_code == 404
    assert all(str(item["id"]) != str(topic) for item in
               client.get("/api/v1/search", params={"q": "合成混排治理验收", "scope": "discussion"}).json()["items"])

    decision = {"action": "approve", "reason": "合成审核", "expectedVersion": created.json()["version"],
                "intentId": "hm-approve-topic-001"}
    endpoint = f"/api/v1/staff/topics/{topic}/decision"
    assert client.post(endpoint, headers=reader, json=decision).status_code == 403
    approved = client.post(endpoint, headers=staff, json=decision)
    assert approved.status_code == 200, approved.text
    assert client.post(endpoint, headers=staff, json=decision).json() == approved.json()

    def published_projection():
        response = client.get(f"/api/v1/discussions/{topic}")
        assert response.status_code == 200
        assert "no-store" in response.headers["cache-control"]
        opening = next(post for post in response.json()["posts"] if post["postNumber"] == 1)
        assert opening["sourceMarkdown"] == source
        assert "formula" in str(opening["blocks"]) and "compass-cat-wave" in str(opening["blocks"])
        assert any(item["id"] == attachment for item in opening["attachments"])
        assert client.get(file_path).content == b"synthetic proof: x^2+y^2=z^2\n"
        page = client.get(f"/discussions/{topic}")
        assert page.status_code == 200
        assert "合成中文推导" in page.text and "compass-cat-wave.png" in page.text
        assert any(str(item["id"]) == str(topic) for item in
                   client.get("/api/v1/search", params={"q": "合成混排治理验收", "scope": "discussion"}).json()["items"])

    published_projection()
    follow = "/api/v1/me/follows/communities/number-theory"
    bookmark = f"/api/v1/me/bookmarks/{topic}"
    assert client.put(follow, headers=reader).json() == {"following": True}
    assert client.put(follow, headers=reader).json() == {"following": True}
    assert client.put(bookmark, headers=reader, json={}).status_code == 200
    assert client.put(bookmark, headers=reader, json={}).status_code == 200
    saved = client.get("/api/v1/me/bookmarks", headers=reader).json()["items"]
    assert sum(item["id"] == topic for item in saved) == 1
    assert all(item["id"] != topic for item in client.get("/api/v1/me/bookmarks", headers=author).json()["items"])
    def feed():
        return client.get("/api/v1/me/following-feed", headers=reader, params={"scope": "saved"}).json()["items"]
    before = next(item for item in feed() if item["id"] == topic)
    reply_payload = {"sourceMarkdown": "合成引用回复", "quoteRef": {"topicId": topic, "postNumber": 1},
                     "intentId": "hm-mixed-quote-001"}
    reply = client.post(f"/api/v1/discussions/{topic}/replies", headers=reader, json=reply_payload)
    assert reply.status_code == 200, reply.text
    assert reply.json()["state"] == "pending"
    assert client.post(f"/api/v1/discussions/{topic}/replies", headers=reader, json=reply_payload).json() == reply.json()
    number = reply.json()["postNumber"]
    assert all(post["postNumber"] != number for post in client.get(f"/api/v1/discussions/{topic}").json()["posts"])
    reply_decision = {"expectedPostVersion": reply.json()["version"], "reason": "合成回复审核",
                      "intentId": "hm-approve-quote-001"}
    reply_endpoint = f"/api/v1/staff/discussions/{topic}/posts/{number}/approve"
    assert client.post(reply_endpoint, headers=reader, json=reply_decision).status_code == 403
    import site_app.writes as writes
    monkeypatch.setattr(writes, "_activity_stamp", lambda conn: "2099-01-01T00:00:00Z")
    reviewed = client.post(reply_endpoint, headers=staff, json=reply_decision)
    assert reviewed.status_code == 200, reviewed.text
    assert client.post(reply_endpoint, headers=staff, json=reply_decision).json() == reviewed.json()
    detail = client.get(f"/api/v1/discussions/{topic}?postNumber={number}").json()
    quote = next(post["quoteRef"] for post in detail["posts"] if post["postNumber"] == number)
    assert quote["topicId"] == topic and quote["postNumber"] == 1 and quote["state"] == "visible"
    notices = client.get("/api/v1/me/notifications", headers=author).json()["items"]
    matching = [item for item in notices if item["topicId"] == topic and item["postNumber"] == number]
    assert len(matching) == 1
    read_path = f"/api/v1/me/notifications/{matching[0]['id']}/read"
    assert client.post(read_path, headers=reader).status_code == 404
    assert client.post(read_path, headers=author).json()["read"] is True
    assert client.post(read_path, headers=author).json()["read"] is True
    after = next(item for item in feed() if item["id"] == topic)
    assert before["lastPublicActivityAt"] != after["lastPublicActivityAt"]
    assert after["lastPublicActivityAt"] == "2099-01-01T00:00:00Z"
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM topic_bookmarks WHERE user_id='user-b' AND topic_id=?", (topic,)).fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM community_follows WHERE user_id='user-b' AND community_id='nt'").fetchone()[0] == 1

    with sqlite3.connect(client.app.state.settings.db_path) as db:
        version = db.execute("SELECT version FROM topics WHERE id=?", (topic,)).fetchone()[0]
    action = {"action": "withdraw_topic", "reason": "合成撤下", "expectedVersion": version,
              "intentId": "hm-withdraw-topic-001"}
    action_path = f"/api/v1/staff/discussions/{topic}/actions"
    assert client.post(action_path, headers=reader, json=action).status_code == 403
    withdrawn = client.post(action_path, headers=staff, json=action)
    assert withdrawn.status_code == 200, withdrawn.text
    assert client.get(f"/api/v1/discussions/{topic}").status_code == 404
    assert client.get(file_path).status_code == 404
    assert all(item["id"] != topic for item in feed())
    assert all(str(item["id"]) != str(topic) for item in
               client.get("/api/v1/search", params={"q": "合成混排治理验收", "scope": "discussion"}).json()["items"])
    assert not any(item["topicId"] == topic and item["postNumber"] == number for item in
                   client.get("/api/v1/me/notifications", headers=author).json()["items"])
    restored = client.post(action_path, headers=staff, json={
        "action": "restore_topic", "reason": "合成复核恢复", "expectedVersion": withdrawn.json()["version"],
        "intentId": "hm-restore-topic-001",
    })
    assert restored.status_code == 200, restored.text
    published_projection()
