"""A frozen demo ranking must not freeze real public activity timestamps."""
import sqlite3
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import site_app.writes as writes
import site_app.read_api as read_api
from site_app.main import create_app


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return cls(2026, 12, 1, 12)
        return cls(2026, 12, 1, 12, tzinfo=timezone.utc).astimezone(tz)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "clock.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "clock-test-secret")
    monkeypatch.setattr(read_api, "datetime", FixedDateTime)
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute("UPDATE communities SET topic_premod=1,reply_premod=1 WHERE id='nt'")
        yield instance


def login(client, email):
    result = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
    assert result.status_code == 200
    client.cookies.clear()
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_public_activity_advances_while_demo_ranking_remains_fixed(client, monkeypatch):
    author = login(client, "lin.an@campus.example")
    reader = login(client, "qiao.bei@outside.example")
    staff = login(client, "s1@campus.example")
    monkeypatch.setattr(writes, "_now", lambda: "2026-11-25T12:00:00Z")
    topic = client.post("/api/v1/discussions", headers=author, json={
        "communityId": "number-theory", "title": "合成动态时钟",
        "sourceMarkdown": "合成主题", "intentId": "hn-clock-topic-001",
    }).json()
    assert topic["state"] == "pending"
    decision = {"action": "approve", "reason": "合成审核", "expectedVersion": topic["version"],
                "intentId": "hn-clock-topic-approve-001"}
    assert client.post(f"/api/v1/staff/topics/{topic['topicId']}/decision", headers=staff, json=decision).status_code == 200
    assert client.put(f"/api/v1/me/bookmarks/{topic['topicId']}", headers=reader, json={}).status_code == 200

    def item():
        entries = client.get("/api/v1/me/following-feed", headers=reader, params={"scope": "saved"}).json()["items"]
        return next(entry for entry in entries if entry["id"] == topic["topicId"])

    assert item()["lastPublicActivityAt"] == "2026-11-25T12:00:00Z"
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET views=1000000000 WHERE id=?", (topic["topicId"],))
    home = client.get("/api/v1/home").json()
    assert home["statsAsOf"] == "2026-11-24T08:00:00Z"
    assert any(entry["id"] == topic["topicId"] and entry["lastPublicActivityAt"] == "2026-11-25T12:00:00Z"
               for entry in home["topTopics"])
    monkeypatch.setattr(writes, "_now", lambda: "2026-11-26T12:00:00Z")
    payload = {"sourceMarkdown": "合成待审回复", "intentId": "hn-clock-reply-001"}
    reply = client.post(f"/api/v1/discussions/{topic['topicId']}/replies", headers=reader, json=payload).json()
    assert reply["state"] == "pending"
    assert item()["lastPublicActivityAt"] == "2026-11-25T12:00:00Z"
    approval = {"expectedPostVersion": reply["version"], "reason": "合成审核",
                "intentId": "hn-clock-reply-approve-001"}
    path = f"/api/v1/staff/discussions/{topic['topicId']}/posts/{reply['postNumber']}/approve"
    first = client.post(path, headers=staff, json=approval)
    assert first.status_code == 200, first.text
    assert item()["lastPublicActivityAt"] == "2026-11-26T12:00:00Z"
    monkeypatch.setattr(writes, "_now", lambda: "2026-11-27T12:00:00Z")
    assert client.post(path, headers=staff, json=approval).json() == first.json()
    assert item()["lastPublicActivityAt"] == "2026-11-26T12:00:00Z"


def test_demo_ranking_excludes_future_activity_and_nonfixture_keeps_normal_rules(client):
    from site_app.db import connect
    from site_app.read_api import _rank_topics, parse_time
    from site_app.ranking import top_ten

    with connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET last_public_activity_at='2999-01-01T00:00:00Z' WHERE id=102")
        as_of = parse_time("2026-11-24T08:00:00Z")
        assert 102 not in top_ten(_rank_topics(db), as_of)
        db.execute("UPDATE topics SET last_public_activity_at='2026-11-25T12:00:00Z' WHERE id=102")
        assert 102 in top_ten(_rank_topics(db), as_of)
        db.execute("DELETE FROM meta WHERE key='stats_as_of'")
        assert 102 not in top_ten(_rank_topics(db), as_of)


def test_activity_stamp_uses_system_clock_with_frozen_stats(client):
    from site_app.db import connect

    before = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with connect(client.app.state.settings.db_path) as db:
        stamp = writes._activity_stamp(db)
    after = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert before <= stamp <= after


def test_new_public_reply_reorders_saved_feed(client, monkeypatch):
    author = login(client, "lin.an@campus.example")
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET topic_premod=0,reply_premod=0 WHERE id='nt'")
    topics = []
    for day in (25, 26):
        monkeypatch.setattr(writes, "_now", lambda d=day: f"2026-11-{d}T12:00:00Z")
        result = client.post("/api/v1/discussions", headers=author, json={
            "communityId": "number-theory", "title": f"合成动态 {day}",
            "sourceMarkdown": "合成主题", "intentId": f"hn-sort-topic-{day}",
        })
        assert result.status_code == 200, result.text
        topics.append(result.json()["topicId"])
        assert client.put(f"/api/v1/me/bookmarks/{topics[-1]}", headers=author, json={}).status_code == 200

    def order():
        return [entry["id"] for entry in
                client.get("/api/v1/me/following-feed", headers=author, params={"scope": "saved"}).json()["items"]]

    assert order()[:2] == topics[::-1]
    monkeypatch.setattr(writes, "_now", lambda: "2026-11-27T12:00:00Z")
    reply = client.post(f"/api/v1/discussions/{topics[0]}/replies", headers=author, json={
        "sourceMarkdown": "合成公开回复", "intentId": "hn-sort-reply-001",
    })
    assert reply.status_code == 200 and reply.json()["state"] == "published"
    assert order()[:2] == topics


def test_withdraw_and_restore_use_reply_approval_time(client, monkeypatch):
    author = login(client, "lin.an@campus.example")
    staff = login(client, "s1@campus.example")
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET topic_premod=0,reply_premod=1 WHERE id='nt'")
    monkeypatch.setattr(writes, "_now", lambda: "2026-11-25T12:00:00Z")
    topic = client.post("/api/v1/discussions", headers=author, json={
        "communityId": "number-theory", "title": "合成审核时间",
        "sourceMarkdown": "合成主题", "intentId": "hn-floor-topic-001",
    }).json()["topicId"]
    assert client.put(f"/api/v1/me/bookmarks/{topic}", headers=author, json={}).status_code == 200

    def activity():
        entries = client.get("/api/v1/me/following-feed", headers=author, params={"scope": "saved"}).json()["items"]
        return next(entry["lastPublicActivityAt"] for entry in entries if entry["id"] == topic)

    numbers = []
    for day in (26, 27):
        monkeypatch.setattr(writes, "_now", lambda d=day: f"2026-11-{d}T08:00:00Z")
        reply = client.post(f"/api/v1/discussions/{topic}/replies", headers=author, json={
            "sourceMarkdown": f"合成待审 {day}", "intentId": f"hn-floor-reply-{day}",
        }).json()
        monkeypatch.setattr(writes, "_now", lambda d=day: f"2026-11-{d}T12:00:00Z")
        approved = client.post(f"/api/v1/staff/discussions/{topic}/posts/{reply['postNumber']}/approve",
                               headers=staff, json={"expectedPostVersion": reply["version"], "reason": "合成审核",
                                                    "intentId": f"hn-floor-approve-{day}"})
        assert approved.status_code == 200, approved.text
        numbers.append(reply["postNumber"])
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        version = db.execute("SELECT version FROM topics WHERE id=?", (topic,)).fetchone()[0]
        post_version = db.execute("SELECT version FROM posts WHERE topic_id=? AND post_number=?",
                                  (topic, numbers[-1])).fetchone()[0]
    path = f"/api/v1/staff/discussions/{topic}/posts/{numbers[-1]}/actions"
    withdrawn = client.post(path, headers=staff, json={
        "action": "withdraw", "reason": "合成撤下", "expectedVersion": version,
        "expectedPostVersion": post_version, "intentId": "hn-floor-withdraw-001",
    })
    assert withdrawn.status_code == 200, withdrawn.text
    assert activity() == "2026-11-26T12:00:00Z"
    restored = client.post(path, headers=staff, json={
        "action": "restore", "reason": "合成恢复", "expectedVersion": withdrawn.json()["version"],
        "expectedPostVersion": withdrawn.json()["postVersion"], "intentId": "hn-floor-restore-001",
    })
    assert restored.status_code == 200, restored.text
    assert activity() == "2026-11-27T12:00:00Z"
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET reply_count=99 WHERE id=?", (topic,))
    uncertain = client.post(path, headers=staff, json={
        "action": "withdraw", "reason": "计数不一致", "expectedVersion": restored.json()["version"],
        "expectedPostVersion": restored.json()["postVersion"], "intentId": "hn-floor-withdraw-002",
    })
    assert uncertain.status_code == 200, uncertain.text
    assert activity() is None
