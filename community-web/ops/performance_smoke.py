"""Replay public read endpoints against a loopback-only synthetic site."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import platform
import sqlite3
import sys
import time
import tomllib
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
ENDPOINTS = (
    ("home", "/api/v1/home"),
    ("communities", "/api/v1/communities"),
    ("problem", "/api/v1/problems/Q-A"),
    ("search", "/api/v1/search?q=%E6%95%B0%E8%AE%BA"),
)
PRIVATE_SENTINELS = (
    b"PRIVATE-FIXTURE-ONLY",
    b"HIDDEN-TITLE-113",
    b"WITHDRAWN-SECRET-TITLE",
    b"FLOOR11-SECRET",
)
COUNTED_TABLES = ("users", "communities", "topics", "posts", "news", "problems", "sources")


@dataclass(frozen=True)
class Sample:
    latency_ms: float
    status_code: int | None
    body_bytes: int | None
    error: str | None = None
    privacy_leak: bool = False


def is_loopback_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost"}
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
            and parsed.port is not None
        )
    except ValueError:
        return False


def percentile(values: list[float] | list[int], p: float) -> float:
    if not values:
        raise ValueError("percentile requires at least one value")
    if not 0 <= p <= 100:
        raise ValueError("percentile must be between 0 and 100")
    ordered = sorted(values)
    rank = max(1, math.ceil((p / 100) * len(ordered)))
    return ordered[rank - 1]


def summarize_samples(samples: list[Sample]) -> dict:
    count = len(samples)
    request_errors = sum(
        sample.status_code is None or sample.status_code >= 400 or sample.privacy_leak
        for sample in samples
    )
    server_errors = sum(sample.status_code is not None and sample.status_code >= 500 for sample in samples)
    body_sizes = [sample.body_bytes for sample in samples if sample.body_bytes is not None]
    latencies = [sample.latency_ms for sample in samples]
    statuses = Counter(str(sample.status_code) if sample.status_code is not None else "request_error" for sample in samples)
    errors = Counter(sample.error for sample in samples if sample.error)
    return {
        "request_count": count,
        "request_error_count": request_errors,
        "server_5xx_count": server_errors,
        "privacy_leak_count": sum(sample.privacy_leak for sample in samples),
        "error_rate_pct": round(request_errors * 100 / count, 2) if count else None,
        "server_5xx_rate_pct": round(server_errors * 100 / count, 2) if count else None,
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 2) if latencies else None,
            "p95": round(percentile(latencies, 95), 2) if latencies else None,
        },
        "response_body_bytes": {
            "p50": percentile(body_sizes, 50) if body_sizes else None,
            "max": max(body_sizes) if body_sizes else None,
        },
        "status_counts": dict(sorted(statuses.items())),
        "request_error_types": dict(sorted(errors.items())),
    }


def source_fingerprint() -> str:
    paths = [
        path
        for path in (ROOT / "site_app").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    ]
    paths.extend((ROOT / "pyproject.toml", ROOT / "uv.lock"))
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def database_snapshot(path: Path | None) -> dict | None:
    if path is None:
        return None
    resolved = path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"synthetic database does not exist: {resolved}")
    uri = resolved.as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=1) as conn:
        counts = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in COUNTED_TABLES
        }
    return {"database_bytes": resolved.stat().st_size, "row_counts": counts}


async def fetch(client: httpx.AsyncClient, base_url: str, path: str, headers: dict[str, str] | None = None) -> Sample:
    started = time.perf_counter()
    try:
        response = await client.get(base_url + path, headers=headers)
        body = response.content
        return Sample(
            latency_ms=(time.perf_counter() - started) * 1000,
            status_code=response.status_code,
            body_bytes=len(body),
            privacy_leak=any(marker in body for marker in PRIVATE_SENTINELS),
        )
    except httpx.RequestError as exc:
        return Sample(
            latency_ms=(time.perf_counter() - started) * 1000,
            status_code=None,
            body_bytes=None,
            error=type(exc).__name__,
        )


async def forum_degradation_check(client: httpx.AsyncClient, base_url: str) -> dict:
    down = {"X-Demo-Forum": "down"}
    home = await client.get(base_url + "/api/v1/home", headers=down)
    problem = await client.get(base_url + "/api/v1/problems/Q-A", headers=down)
    discussion = await client.get(base_url + "/api/v1/discussions/102?postNumber=3", headers=down)
    home_data = home.json() if home.status_code == 200 else {}
    problem_data = problem.json() if problem.status_code == 200 else {}
    discussion_data = discussion.json() if discussion.headers.get("content-type", "").startswith("application/json") else {}
    passed = (
        home.status_code == 200
        and bool(home_data.get("news"))
        and home_data.get("topicsState") == "unavailable"
        and not home_data.get("topTopics")
        and problem.status_code == 200
        and problem_data.get("problemUid") == "Q-A"
        and discussion.status_code == 503
        and discussion_data.get("error", {}).get("code") == "forum_unavailable"
        and not any(
            marker in response.content
            for response in (home, problem, discussion)
            for marker in PRIVATE_SENTINELS
        )
    )
    return {
        "passed": passed,
        "home_http": home.status_code,
        "home_news_count": len(home_data.get("news", [])),
        "home_topics_state": home_data.get("topicsState"),
        "problem_http": problem.status_code,
        "problem_uid": problem_data.get("problemUid"),
        "discussion_http": discussion.status_code,
        "discussion_error_code": discussion_data.get("error", {}).get("code"),
    }


async def run(args: argparse.Namespace) -> dict:
    base_url = args.base_url.rstrip("/")
    limits = httpx.Limits(max_connections=args.concurrency, max_keepalive_connections=args.concurrency)
    timeout = httpx.Timeout(args.timeout_seconds)
    async with httpx.AsyncClient(limits=limits, timeout=timeout, trust_env=False) as client:
        cold_samples = {}
        for name, path in ENDPOINTS:
            cold_samples[name] = [await fetch(client, base_url, path)]
        bad_cold = {
            name: summarize_samples(samples)
            for name, samples in cold_samples.items()
            if samples[0].status_code != 200 or samples[0].privacy_leak
        }
        if bad_cold:
            raise RuntimeError(f"first-read check failed; load replay not started: {bad_cold}")

        for _, path in ENDPOINTS:
            warmup = await fetch(client, base_url, path)
            if warmup.status_code != 200 or warmup.privacy_leak:
                raise RuntimeError(f"warmup check failed for {path}: {asdict(warmup)}")

        dataset_before = database_snapshot(Path(args.database_path) if args.database_path else None)
        load_started = datetime.now(UTC)
        started = time.perf_counter()
        deadline = started + args.duration_seconds
        hot_samples: dict[str, list[Sample]] = defaultdict(list)

        async def worker(worker_id: int) -> None:
            sequence = 0
            while time.perf_counter() < deadline:
                index = (worker_id + sequence) % len(ENDPOINTS)
                name, path = ENDPOINTS[index]
                hot_samples[name].append(await fetch(client, base_url, path))
                sequence += 1

        await asyncio.gather(*(worker(worker_id) for worker_id in range(args.concurrency)))
        actual_seconds = time.perf_counter() - started
        load_finished = datetime.now(UTC)
        degradation = await forum_degradation_check(client, base_url)

    dataset_after = database_snapshot(Path(args.database_path) if args.database_path else None)
    rows_unchanged = None
    if dataset_before is not None and dataset_after is not None:
        rows_unchanged = dataset_before["row_counts"] == dataset_after["row_counts"]
        if not rows_unchanged:
            raise RuntimeError("read-only replay changed synthetic database row counts")

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    report = {
        "schema_version": 1,
        "started_at_utc": load_started.isoformat(),
        "finished_at_utc": load_finished.isoformat(),
        "base_url": base_url,
        "application_version": project["version"],
        "source_sha256": source_fingerprint(),
        "runtime": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "logical_cpu_count": os.cpu_count(),
        },
        "load": {
            "scheduled_seconds": args.duration_seconds,
            "actual_seconds": round(actual_seconds, 2),
            "concurrency": args.concurrency,
            "request_timeout_seconds": args.timeout_seconds,
            "dispatch_policy": "each worker rotates through the fixed endpoint list",
        },
        "dataset": {
            "before": dataset_before,
            "after": dataset_after,
            "row_counts_unchanged": rows_unchanged,
        },
        "first_read_after_process_ready": {
            "note": "one request per endpoint before endpoint warmup; not a cold OS or database restart",
            "endpoints": {name: summarize_samples(samples) for name, samples in cold_samples.items()},
        },
        "hot_replay": {name: summarize_samples(hot_samples[name]) for name, _ in ENDPOINTS},
        "forum_degradation": degradation,
    }
    if not degradation["passed"]:
        raise RuntimeError(f"forum degradation check failed: {degradation}")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--duration-seconds", type=int, default=300)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--timeout-seconds", type=float, default=10)
    parser.add_argument("--database-path", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "ops" / "performance-run-2026-11-26.json")
    args = parser.parse_args()
    if not is_loopback_url(args.base_url):
        parser.error("--base-url must be plain HTTP on 127.0.0.1 or localhost with an explicit port")
    if not 1 <= args.duration_seconds <= 3600:
        parser.error("--duration-seconds must be between 1 and 3600")
    if not 1 <= args.concurrency <= 200:
        parser.error("--concurrency must be between 1 and 200")
    if args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive")
    return args


def main() -> None:
    args = parse_args()
    report = asyncio.run(run(args))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
