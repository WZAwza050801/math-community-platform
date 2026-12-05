"""Run HB using a new synthetic database and an ephemeral loopback listener."""
import asyncio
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

import uvicorn

ROOT = Path(__file__).resolve().parents[3]
FROZEN = ROOT / "_scratch/l184-web-frozen-v6/community-web"
EVIDENCE = Path(__file__).parent
MANIFEST = Path(os.environ["LOCALAPPDATA"]) / "MathCommunityDemo/L184-guarded-demo-v6/code-sha256.json"


def hashes(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob("*")) if p.is_file()
            and "__pycache__" not in p.parts and p.suffix != ".pyc"}


def main():
    expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if hashes(FROZEN / "site_app") != expected:
        raise RuntimeError("Frozen site code differs from v6 manifest")
    target = Path(tempfile.mkdtemp(prefix="l184-news-hb-"))
    sys.path.insert(0, str(FROZEN))
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    results = []
    for floors in (100, 1000):
        db_path = target / f"site-{floors}.sqlite"
        subprocess.run([sys.executable, str(FROZEN / "docs/worklog/l184/make-long-thread.py"),
                        str(db_path), "--floors", str(floors)], cwd=FROZEN, check=True)
        with sqlite3.connect(db_path) as db:
            assert db.execute("UPDATE news SET post_number=70 WHERE id='news-demo-01' AND topic_id=102").rowcount == 1
            assert db.execute("SELECT state FROM posts WHERE topic_id=102 AND post_number=70").fetchone() == ("published",)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        for key in list(os.environ):
            if key.startswith(("PILOT_", "PROBLEM_", "EDITORIAL_", "PUBLIC_RESEARCH_")):
                os.environ.pop(key, None)
        os.environ.update({"SITE_ENV": "test", "DEMO_FIXTURES": "0", "COMMUNITY_DB": str(db_path),
                           "SESSION_SECRET": secrets.token_urlsafe(40), "PUBLIC_ORIGIN": base})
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
            env = {**os.environ, "HB_BASE": base, "HB_DB": str(db_path), "HB_FLOORS": str(floors),
                   "HB_EVIDENCE": str(EVIDENCE), "PYTHONUTF8": "1"}
            result = subprocess.run([r"C:\Python313\python.exe", str(EVIDENCE / "news-long-thread-hb-browser.py")],
                                    env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
            if result.returncode:
                raise RuntimeError(result.stderr)
            results.append(json.loads(result.stdout))
        finally:
            server.should_exit = True
            thread.join(timeout=20)
            listener.close()
            if thread.is_alive():
                raise RuntimeError("Synthetic server did not stop")
    if hashes(FROZEN / "site_app") != expected:
        raise RuntimeError("Frozen site code changed during test")
    output = {"fixture_directory": str(target), "transport": "loopback HTTP",
              "identity": "anonymous", "site_manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
              "frozen_site_matches_v6_manifest_before_after": True, "runs": results}
    with (EVIDENCE / "news-long-thread-hb-result.json").open("x", encoding="utf-8") as out:
        json.dump(output, out, ensure_ascii=False, indent=2)
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
