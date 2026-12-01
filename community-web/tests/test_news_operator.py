from argparse import Namespace
from contextlib import closing

from news_operator import __main__ as operator


def test_retries_and_website_idempotency_keep_generated_work_in_review(tmp_path, monkeypatch):
    candidate = {
        "source_name": "数学研究",
        "source_url": "https://example.org/ai-mathematics",
        "source_title": "AI and mathematics",
        "published_on": "2026-11-28",
        "evidence": "A mathematician discusses AI and research.",
    }
    monkeypatch.setattr(operator, "FEEDS", (("test", "https://example.org/feed"),))
    monkeypatch.setattr(operator, "read_feed", lambda *_: [candidate])
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setenv("NEWS_MODEL_ENDPOINT", "https://model.example/v1/chat/completions")
    monkeypatch.setenv("NEWS_MODEL_KEY", "model-key")
    monkeypatch.setenv("NEWS_MODEL", "model")
    monkeypatch.setenv("NEWS_SITE_TOKEN", "site-token")
    draft = {"relevant": True, "reason": "科研讨论", "title": "数学与 AI",
             "summary": "一位数学家讨论研究工具。", "body": "原文讨论了 AI 对研究的影响。",
             "template": "opinion", "event_key": "ai-math"}
    monkeypatch.setattr(operator, "classify", lambda *_: draft)
    submissions = []

    def fake_request(url, data, token, timeout=30):
        submissions.append((url, data))
        return {"newsIds": ["news-123"], "created": 1, "published": 0}

    monkeypatch.setattr(operator, "request_json", fake_request)
    args = Namespace(site="https://community.example", limit=5)
    with closing(operator.db_connect(tmp_path / "operator.sqlite")) as db:
        first = operator.run_exclusive(args, db)
        second = operator.run_exclusive(args, db)
        assert first["drafted"] == 1 and second["drafted"] == 0
        assert len(submissions) == 1
        assert submissions[0][0].endswith("/api/v1/staff/news/ingest")
        assert "publish" not in submissions[0][0]
        assert submissions[0][1]["intentId"].startswith("news-operator-")
        assert submissions[0][1]["items"][0]["sourceUrl"] == candidate["source_url"]
        row = db.execute("SELECT status, news_id, template FROM candidates").fetchone()
        assert tuple(row) == ("drafted", "news-123", "opinion")


def test_unavailable_model_retains_discovered_candidates(tmp_path, monkeypatch):
    monkeypatch.setattr(operator, "FEEDS", (("test", "https://example.org/feed"),))
    monkeypatch.setattr(operator, "read_feed", lambda *_: [{
        "source_name": "test", "source_url": "https://example.org/article", "source_title": "News",
        "published_on": None, "evidence": "An article.",
    }])
    for key in ("TAVILY_API_KEY", "NEWS_MODEL_ENDPOINT", "NEWS_MODEL_KEY", "NEWS_MODEL", "NEWS_SITE_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    with closing(operator.db_connect(tmp_path / "operator.sqlite")) as db:
        result = operator.run_exclusive(Namespace(site="http://localhost", limit=1), db)
        assert result["discovered"] == 1 and result["drafted"] == 0
        assert db.execute("SELECT status FROM candidates").fetchone()[0] == "pending"


def test_concurrent_run_is_skipped(tmp_path):
    path = tmp_path / "operator.sqlite"
    with closing(operator.db_connect(path)) as first, closing(operator.db_connect(path)) as second:
        first.execute("INSERT INTO leases VALUES ('news-operator','9999-01-01T00:00:00+00:00')")
        first.commit()
        assert operator.run_exclusive(Namespace(site="http://localhost", limit=1), second) == {
            "skipped": "another run is active"
        }


def test_retry_after_unknown_website_result_reuses_exact_generated_content(tmp_path, monkeypatch):
    item = {
        "source_name": "test", "source_url": "https://example.org/article", "source_title": "AI math",
        "published_on": None, "evidence": "A research discussion.",
    }
    monkeypatch.setattr(operator, "FEEDS", (("test", "https://example.org/feed"),))
    monkeypatch.setattr(operator, "read_feed", lambda *_: [item])
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    for name, value in {
        "NEWS_MODEL_ENDPOINT": "https://model.example", "NEWS_MODEL_KEY": "key",
        "NEWS_MODEL": "model", "NEWS_SITE_TOKEN": "token",
    }.items():
        monkeypatch.setenv(name, value)
    draft = {"relevant": True, "reason": "研究讨论", "title": "数学与 AI",
             "summary": "摘要", "body": "正文", "template": "brief", "event_key": "math-ai"}
    classifications = []
    monkeypatch.setattr(operator, "classify", lambda *_: classifications.append(1) or draft)
    requests = []

    def unstable_request(url, payload, token, timeout=30):
        requests.append(payload)
        if len(requests) == 1:
            raise TimeoutError("response was lost")
        return {"newsIds": ["news-123"], "reused": 0}

    monkeypatch.setattr(operator, "request_json", unstable_request)
    args = Namespace(site="http://localhost", limit=1)
    with closing(operator.db_connect(tmp_path / "operator.sqlite")) as db:
        assert operator.run_exclusive(args, db)["drafted"] == 0
        assert operator.run_exclusive(args, db)["drafted"] == 1
        assert len(classifications) == 1
        assert requests[0] == requests[1]


def test_related_sources_attach_to_existing_event_without_second_draft(tmp_path, monkeypatch):
    first = {
        "source_name": "test", "source_url": "https://example.org/a", "source_title": "AI math",
        "published_on": None, "evidence": "A research discussion.",
    }
    second = {**first, "source_url": "https://other.example/b"}
    monkeypatch.setattr(operator, "FEEDS", (("test", "https://example.org/feed"),))
    monkeypatch.setattr(operator, "read_feed", lambda *_: [first, second])
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    for name, value in {
        "NEWS_MODEL_ENDPOINT": "https://model.example", "NEWS_MODEL_KEY": "key",
        "NEWS_MODEL": "model", "NEWS_SITE_TOKEN": "token",
    }.items():
        monkeypatch.setenv(name, value)
    draft = {"relevant": True, "reason": "研究讨论", "title": "数学与 AI", "summary": "摘要",
             "body": "正文", "template": "brief", "event_key": "math-ai"}
    monkeypatch.setattr(operator, "classify", lambda *_: draft)
    requests = []
    monkeypatch.setattr(operator, "request_json",
                        lambda url, payload, token, timeout=30: requests.append(payload) or {"newsIds": ["news-123"]})
    with closing(operator.db_connect(tmp_path / "operator.sqlite")) as db:
        result = operator.run_exclusive(Namespace(site="http://localhost", limit=5), db)
        assert result["drafted"] == 1 and len(requests) == 1
        assert {row["status"] for row in db.execute("SELECT status FROM candidates")} == {"drafted", "related"}
