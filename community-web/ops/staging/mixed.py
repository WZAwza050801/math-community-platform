"""Run a mixed read/write rehearsal against a fresh synthetic SQLite database on loopback."""

import argparse
import asyncio
from contextlib import closing
import json
import os
from pathlib import Path
import random
import secrets
import socket
import sqlite3
import subprocess
import sys
import time

import httpx

from ops.performance_smoke import ENDPOINTS, PRIVATE_SENTINELS, Sample, summarize_samples
from site_app.db import connect, hash_password, init_db, reindex, seed_demo
from site_app.pilot_mail import password_hash

TOPIC = 102


def seed(path, accounts, campus_auth):
    init_db(path)
    with closing(connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        seed_demo(db)
        db.executemany(
            """INSERT INTO users (forum_user_id, handle, email, password_hash, nickname, email_verified, roles)
               VALUES (?, ?, ?, ?, ?, 1, '["member"]')""",
            [(uid, uid, uid + "@outside.example",
              password_hash(password) if campus_auth else hash_password(password, uid), uid)
             for uid, password in accounts],
        )
        db.executemany(
            """INSERT INTO problems (problem_uid, title, statement, overall_status, scope_kind, classifications)
               VALUES (?, ?, ?, 'pending_verification', 'full', '[]')""",
            [(f"load-{i}", f"Synthetic problem {i}", "A synthetic mathematics problem for capacity rehearsal.")
             for i in range(1230)],
        )
        reindex(db)


async def exercise(origin, accounts, seconds, login_ramp):
    measurements = {name: [] for name in ("read", "login", "reply", "retry", "mine", "public")}
    issue = []
    print("Mixed rehearsal started", flush=True)
    async with httpx.AsyncClient(timeout=12, limits=httpx.Limits(max_connections=180, max_keepalive_connections=120),
                                 trust_env=False) as client:
        async def send(kind, method, path, **kwargs):
            started = time.monotonic()
            try:
                result = await client.request(method, origin + path, **kwargs)
            except httpx.RequestError as exc:
                measurements[kind].append(Sample((time.monotonic() - started) * 1000, None, None, type(exc).__name__))
                return None
            leak = any(marker in result.content for marker in PRIVATE_SENTINELS)
            measurements[kind].append(Sample((time.monotonic() - started) * 1000,
                                             result.status_code, len(result.content), privacy_leak=leak))
            if result.status_code != 200 or leak:
                return None
            return result.json()

        async def reader(i):
            rand = random.Random(i)
            await asyncio.sleep(rand.uniform(0, 1.5))
            while time.monotonic() < deadline:
                _, path = rand.choice(ENDPOINTS)
                await send("read", "GET", path)
                await asyncio.sleep(rand.uniform(1, 2.5))

        async def writer(i, uid, password):
            await asyncio.sleep(i / len(accounts) * login_ramp)
            login = await send("login", "POST", "/api/v1/auth/login",
                               json={"email": uid + "@outside.example", "password": password})
            if not login or login["user"]["forumUserId"] != uid:
                issue.append("login")
                return
            headers = {"Authorization": "Bearer " + login["token"]}
            payload = {"sourceMarkdown": f"Synthetic reply {uid}. $$x^2+y^2=z^2$$", "intentId": uid}
            url = f"/api/v1/discussions/{TOPIC}/replies"
            result = await send("reply", "POST", url, headers=headers, json=payload)
            if not result or result["state"] != "published":
                issue.append("reply")
                return
            retry = await send("retry", "POST", url, headers=headers, json=payload)
            if retry != result:
                issue.append("duplicate response")
            mine = await send("mine", "GET", "/api/v1/me/posts", headers=headers)
            if not mine or [(p["postNumber"], p["sourceMarkdown"]) for p in mine["replies"]] != [
                (result["postNumber"], payload["sourceMarkdown"])
            ]:
                issue.append("private identity or content mismatch")
            public = await send("public", "GET", f"/api/v1/discussions/{TOPIC}?postNumber={result['postNumber']}")
            if not public or public["targetState"] != "visible" or not any(
                p["postNumber"] == result["postNumber"] and p["sourceMarkdown"] == payload["sourceMarkdown"]
                for p in public["posts"]
            ):
                issue.append("public mismatch")

        deadline = time.monotonic() + seconds
        await asyncio.gather(*(reader(i) for i in range(len(accounts))),
                             *(writer(i, uid, password) for i, (uid, password) in enumerate(accounts)))
    return {name: summarize_samples(values) for name, values in measurements.items()}, issue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work_dir", type=Path, help="New directory for synthetic results")
    parser.add_argument("--users", type=int, default=100, choices=range(1, 151), metavar="1..150")
    parser.add_argument("--seconds", type=int, default=90, choices=range(10, 601), metavar="10..600")
    parser.add_argument("--login-ramp", type=float, metavar="SECONDS")
    parser.add_argument("--campus-auth", action="store_true", help="Use the staging login policy with scrypt accounts")
    args = parser.parse_args()
    if args.login_ramp is None:
        args.login_ramp = min(6, args.seconds / 4)
    if not 0 <= args.login_ramp < args.seconds - 5:
        parser.error("--login-ramp must leave at least five seconds of overlap with the readers")
    os.umask(0o077)
    args.work_dir.mkdir(mode=0o700)
    database = args.work_dir.resolve() / "synthetic.sqlite"
    accounts = [(f"pilot-{i:03}", secrets.token_urlsafe(16)) for i in range(args.users)]
    seed(database, accounts, args.campus_auth)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(256)
    port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    env = dict(os.environ, SITE_ENV="staging" if args.campus_auth else "test",
               DEMO_FIXTURES="0" if args.campus_auth else "1", SESSION_SECRET=secrets.token_hex(32),
               COMMUNITY_DB=str(database), PUBLIC_ORIGIN=origin)
    with (args.work_dir / "server.log").open("wb") as log:
        try:
            child = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "site_app.main:app", "--fd", str(listener.fileno()),
                 "--no-access-log", "--no-proxy-headers"], env=env, pass_fds=(listener.fileno(),),
                stdout=log, stderr=subprocess.STDOUT,
            )
        finally:
            listener.close()
        try:
            with httpx.Client(timeout=0.8, trust_env=False) as probe:
                for _ in range(60):
                    try:
                        if probe.get(origin + "/health/live").status_code == 200:
                            break
                    except httpx.RequestError:
                        pass
                    if child.poll() is not None:
                        raise RuntimeError("Synthetic test process exited")
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Synthetic test process did not become ready")
            report, issues = asyncio.run(exercise(origin, accounts, args.seconds, args.login_ramp))
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
    with closing(sqlite3.connect(database)) as db:
        rows = db.execute("""SELECT author_id, count(*) FROM posts WHERE author_id LIKE 'pilot-%'
                             GROUP BY author_id ORDER BY author_id""").fetchall()
    expected = [(uid, 1) for uid, _ in accounts]
    result = {
        "users": args.users, "seconds": args.seconds, "synthetic_problem_rows": 1230,
        "campus_auth": args.campus_auth,
        "login_ramp_seconds": args.login_ramp,
        "stored_reply_count": sum(count for _, count in rows), "stored_replies_exact": rows == expected,
        "issues": issues, "measurements": report,
    }
    result["passed"] = result["stored_replies_exact"] and not issues and all(
        value["request_count"] and not value["request_error_count"] for value in report.values()
    )
    result["latency_target_met"] = all(
        row["latency_ms"]["p95"] is not None
        and row["latency_ms"]["p95"] <= (1000 if name in {"read", "mine", "public"} else 2000)
        for name, row in report.items()
    )
    output = json.dumps(result, indent=2)
    (args.work_dir / "mixed-report.json").write_text(output + "\n", encoding="utf-8")
    print(output)
    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
