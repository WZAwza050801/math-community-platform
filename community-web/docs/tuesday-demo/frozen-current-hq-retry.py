"""Retry HQ setup using a separate cache, preserving the failed offline log."""
from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time

here = Path(__file__).resolve()
tools = runpy.run_path(str(here.with_name("frozen-current-hq-run.py")))
WEB, DEST, TEMP, TREES, FILES, SAMPLE = (tools[key] for key in ("WEB", "DEST", "TEMP", "TREES", "FILES", "SAMPLE"))
tree, digest = tools["tree"], tools["digest"]
frozen = DEST / "community-web"
sample = DEST / SAMPLE
retry_rel = here.relative_to(WEB / "docs").as_posix()


def source_trees_match() -> bool:
    for name in TREES:
        current = tree(WEB / name)
        if name == "docs":
            current.pop(retry_rel, None)
        if current != tree(frozen / name):
            return False
    return all(digest(WEB / name) == digest(frozen / name) for name in FILES)


def main() -> None:
    if not (DEST / "setup.log").is_file() or (DEST / "result.json").exists():
        raise RuntimeError("Expected failed offline setup and no completed result")
    if not source_trees_match() or digest(WEB.parent / SAMPLE) != digest(sample):
        raise RuntimeError("Source or sample changed since the failed snapshot")
    cache, system = TEMP / "retry-cache", TEMP / "retry-system"
    if cache.exists() or system.exists():
        raise RuntimeError("Retry directories already exist")
    cache.mkdir()
    system.mkdir()
    env = os.environ.copy()
    for key in list(env):
        if (key.startswith(("PILOT_", "PROBLEM_", "EDITORIAL_", "PUBLIC_RESEARCH_"))
                or key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT",
                           "COMMUNITY_DB", "SESSION_SECRET", "PUBLIC_ORIGIN", "SITE_ENV", "DEMO_FIXTURES",
                           "UV_OFFLINE", "UV_CACHE_DIR")):
            env.pop(key, None)
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               TEMP=str(system), TMP=str(system))
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required")
    with (DEST / "setup-retry.log").open("x", encoding="utf-8") as log:
        subprocess.run([uv, "sync", "--locked", "--cache-dir", str(cache), "--python", sys.executable],
                       cwd=frozen, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=300)
    python = frozen / ".venv" / "Scripts" / "python.exe"
    with (DEST / "preflight-retry.log").open("x", encoding="utf-8") as log:
        subprocess.run([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        "tests/test_research_release_check_l188.py"], cwd=frozen, env=env,
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    if not source_trees_match():
        raise RuntimeError("Source or snapshot changed during dependency setup")
    expected, sample_hash = tree(frozen), digest(sample)
    (DEST / "manifest-before.json").write_text(
        json.dumps({"files": expected, "sample_sha256": sample_hash, "setup": "isolated network cache"},
                   indent=2, sort_keys=True), encoding="utf-8")
    started = time.monotonic()
    with (DEST / "pytest-retry.log").open("x", encoding="utf-8") as log:
        test = subprocess.run([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                               "--basetemp", str(TEMP / "pytest-retry")],
                              cwd=frozen, env=env, stdout=log, stderr=subprocess.STDOUT)
    after = tree(frozen)
    report = {"exit_code": test.returncode, "seconds": round(time.monotonic() - started, 2),
              "snapshot_unchanged": after == expected,
              "external_fixture_unchanged": sample.exists() and digest(sample) == sample_hash,
              "before_count": len(expected), "after_count": len(after), "snapshot": str(DEST),
              "temp": str(TEMP), "setup": "locked with isolated network cache"}
    (DEST / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)
    if test.returncode or not report["snapshot_unchanged"] or not report["external_fixture_unchanged"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
