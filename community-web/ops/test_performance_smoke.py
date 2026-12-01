import sqlite3

import pytest

from ops.performance_smoke import (
    Sample,
    database_snapshot,
    is_loopback_url,
    percentile,
    summarize_samples,
)


def test_percentile_uses_nearest_rank_for_even_and_tail_percentiles():
    assert percentile([1, 2, 3, 4], 50) == 2
    assert percentile([1, 2, 3, 4], 95) == 4


def test_percentile_rejects_empty_input_and_out_of_range_percentile():
    with pytest.raises(ValueError):
        percentile([], 50)
    with pytest.raises(ValueError):
        percentile([1], 101)


def test_summary_separates_http_5xx_and_request_errors():
    summary = summarize_samples(
        [
            Sample(latency_ms=10, status_code=200, body_bytes=12),
            Sample(latency_ms=20, status_code=503, body_bytes=22),
            Sample(latency_ms=30, status_code=None, body_bytes=0, error="ConnectError"),
        ]
    )

    assert summary["request_count"] == 3
    assert summary["request_error_count"] == 2
    assert summary["server_5xx_count"] == 1
    assert summary["error_rate_pct"] == pytest.approx(66.67)
    assert summary["server_5xx_rate_pct"] == pytest.approx(33.33)
    assert summary["latency_ms"] == {"p50": 20, "p95": 30}
    assert summary["response_body_bytes"] == {"p50": 12, "max": 22}


def test_summary_empty_window_has_null_rates_and_percentiles():
    summary = summarize_samples([])

    assert summary["request_count"] == 0
    assert summary["error_rate_pct"] is None
    assert summary["server_5xx_rate_pct"] is None
    assert summary["latency_ms"] == {"p50": None, "p95": None}


def test_private_marker_is_counted_as_a_request_error():
    summary = summarize_samples(
        [Sample(latency_ms=10, status_code=200, body_bytes=40, privacy_leak=True)]
    )

    assert summary["privacy_leak_count"] == 1
    assert summary["request_error_count"] == 1
    assert summary["error_rate_pct"] == 100


def test_database_snapshot_returns_only_allowlisted_table_counts(tmp_path):
    database = tmp_path / "synthetic.sqlite"
    tables = ("users", "communities", "topics", "posts", "news", "problems", "sources")
    with sqlite3.connect(database) as conn:
        for table in tables:
            conn.execute(f"CREATE TABLE {table} (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO users VALUES ('synthetic-user')")

    snapshot = database_snapshot(database)

    assert snapshot["row_counts"]["users"] == 1
    assert all(snapshot["row_counts"][table] == 0 for table in tables[1:])
    assert "synthetic-user" not in str(snapshot)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://127.0.0.1:8765", True),
        ("http://localhost:8765", True),
        ("https://example.com", False),
        ("file:///tmp/data", False),
        ("http://user:pass@127.0.0.1:8765", False),
    ],
)
def test_benchmark_only_accepts_plain_loopback_urls(url, expected):
    assert is_loopback_url(url) is expected
