"""Isolated mixed-content browser check; never touches the active demo."""
import asyncio
from contextlib import closing
import gc
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

import httpx
import uvicorn

WEB = Path(__file__).resolve().parents[2]
EVIDENCE = Path(__file__).resolve().parent
FILES = ("site_app/main.py", "site_app/writes.py", "site_app/read_api.py", "site_app/textutil.py")


def hashes():
    return {name: hashlib.sha256((WEB / name).read_bytes()).hexdigest() for name in FILES}


def setup(base, db_path):
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("UPDATE communities SET topic_premod=1,reply_premod=1 WHERE id='nt'")
    with httpx.Client(base_url=base, trust_env=False, timeout=30) as client:
        def login(email):
            response = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
            response.raise_for_status()
            client.cookies.clear()
            return {"Authorization": "Bearer " + response.json()["token"]}

        author = login("lin.an@campus.example")
        reader = login("qiao.bei@outside.example")
        staff = login("s1@campus.example")
        upload = client.post("/api/v1/me/file-drafts/hp-tex-upload-001",
                             params={"name": "hp-synthetic-proof.tex"},
                             headers={**author, "Content-Type": "application/octet-stream"},
                             content=b"synthetic proof: x^2+y^2=z^2\n")
        upload.raise_for_status()
        attachment = upload.json()["attachmentId"]
        payload = {"communityId": "number-theory", "title": "HP合成混排浏览器验收",
                   "sourceMarkdown": "合成中文推导 \\(x^2+y^2=z^2\\) :emoji[compass-cat-wave]:",
                   "topicKind": "proof_attempt", "attachmentIds": [attachment], "intentId": "hp-topic-001"}
        created = client.post("/api/v1/discussions", headers=author, json=payload)
        created.raise_for_status()
        topic = created.json()["topicId"]
        assert created.json()["state"] == "pending"
        assert client.get(f"/api/v1/discussions/{topic}").status_code == 404
        assert client.get(f"/api/v1/attachments/{attachment}/content").status_code == 404
        approved = client.post(f"/api/v1/staff/topics/{topic}/decision", headers=staff, json={
            "action": "approve", "reason": "HP合成审核", "expectedVersion": created.json()["version"],
            "intentId": "hp-topic-approve-001"})
        approved.raise_for_status()
        reply = client.post(f"/api/v1/discussions/{topic}/replies", headers=reader, json={
            "sourceMarkdown": "HP合成引用回复", "quoteRef": {"topicId": topic, "postNumber": 1},
            "intentId": "hp-reply-001"})
        reply.raise_for_status()
        assert reply.json()["state"] == "pending"
        floor = reply.json()["postNumber"]
        assert all(p["postNumber"] != floor for p in client.get(f"/api/v1/discussions/{topic}").json()["posts"])
        reviewed = client.post(f"/api/v1/staff/discussions/{topic}/posts/{floor}/approve", headers=staff, json={
            "expectedPostVersion": reply.json()["version"], "reason": "HP合成回复审核",
            "intentId": "hp-reply-approve-001"})
        reviewed.raise_for_status()
        with closing(sqlite3.connect(db_path)) as db:
            version = db.execute("SELECT version FROM topics WHERE id=?", (topic,)).fetchone()[0]
        return {"topic": topic, "floor": floor, "attachment": attachment, "version": version}


def main():
    run_id = secrets.token_hex(4)
    artifacts = [EVIDENCE / f"mixed-browser-hp-{run_id}-{width}.png" for width in (1100, 390)]
    result_path = EVIDENCE / f"mixed-browser-hp-{run_id}-result.json"
    if any(path.exists() for path in [*artifacts, result_path]):
        raise RuntimeError("Evidence already exists; refusing to overwrite")
    before = hashes()
    with tempfile.TemporaryDirectory(prefix="l184-hp-", ignore_cleanup_errors=True) as directory:
        db_path = Path(directory) / "synthetic.sqlite"
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        for key in list(os.environ):
            if key.startswith(("PILOT_", "PROBLEM_", "EDITORIAL_", "PUBLIC_RESEARCH_")):
                os.environ.pop(key, None)
        os.environ.update({"SITE_ENV": "test", "DEMO_FIXTURES": "1", "COMMUNITY_DB": str(db_path),
                           "SESSION_SECRET": secrets.token_urlsafe(40), "PUBLIC_ORIGIN": base})
        sys.path.insert(0, str(WEB))
        from site_app.main import create_app
        if os.name == "nt":
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", log_level="error",
                                                lifespan="on", ws="none", loop="none",
                                                proxy_headers=False, access_log=False))
        thread = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 20
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                threading.Event().wait(.05)
            if not server.started:
                raise RuntimeError("Synthetic server failed to start")
            fixture = setup(base, db_path)
            env = {**os.environ, "HP_BASE": base, "HP_FIXTURE": json.dumps(fixture), "HP_RUN": run_id,
                   "HP_EVIDENCE": str(EVIDENCE), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
            browser = subprocess.run([r"C:\Python313\python.exe", str(EVIDENCE / "mixed-browser-hp-browser.py")],
                                     env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
            if browser.returncode:
                raise RuntimeError("Browser check failed:\n" + browser.stderr[-10000:])
            observations = json.loads(browser.stdout)
        finally:
            server.should_exit = True
            thread.join(timeout=20)
            listener.close()
            if thread.is_alive():
                raise RuntimeError("Synthetic server did not stop")
            gc.collect()
    if Path(directory).exists():
        raise RuntimeError("Synthetic database was not removed; retained at " + directory)
    after = hashes()
    if before != after:
        raise RuntimeError("Relevant source files changed during the run")
    result = {"transport": "isolated loopback HTTP", "database": "temporary synthetic SQLite, removed",
              "fixture": fixture, "source_sha256_before_after": before, "browser": observations}
    with result_path.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
