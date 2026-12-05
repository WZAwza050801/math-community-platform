"""Check a mixed topic's open-page guard using only a disposable local site."""
import asyncio
import gc
import hashlib
import json
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

WEB = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SOURCES = (
    "site_app/main.py", "site_app/writes.py", "site_app/read_api.py",
    "site_app/textutil.py", "site_app/templates/discussion.html",
    "site_app/static/discussion-guard.js",
    "docs/tuesday-demo/mixed-browser-hp-run.py",
    "docs/tuesday-demo/mixed-guard-hr-run.py",
    "docs/tuesday-demo/mixed-guard-hr-browser.py",
)


def hashes():
    return {name: hashlib.sha256((WEB / name).read_bytes()).hexdigest() for name in SOURCES}


def main():
    run_id = secrets.token_hex(4)
    result_path = OUT / f"mixed-guard-hr-{run_id}-result.json"
    if any((OUT / f"mixed-guard-hr-{run_id}-{width}.png").exists() for width in (1100, 390)) or result_path.exists():
        raise RuntimeError("Evidence already exists")
    hp = runpy.run_path(str(OUT / "mixed-browser-hp-run.py"))
    before = hashes()
    with tempfile.TemporaryDirectory(prefix="l184-hr-") as directory:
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
        import uvicorn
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
            fixture = hp["setup"](base, db_path)
            env = {**os.environ, "HR_BASE": base, "HR_FIXTURE": json.dumps(fixture), "HR_RUN": run_id,
                   "HR_EVIDENCE": str(OUT), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
            browser = subprocess.run([r"C:\Python313\python.exe", str(OUT / "mixed-guard-hr-browser.py")],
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
        raise RuntimeError("Synthetic database was not removed: " + directory)
    if hashes() != before:
        raise RuntimeError("Tracked source files changed during the run")
    result = {"transport": "isolated loopback HTTP", "database": "temporary synthetic SQLite, removed",
              "fixture": fixture, "tracked_source_sha256": before, "browser": observations}
    with result_path.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
