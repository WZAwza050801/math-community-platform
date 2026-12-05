"""Freeze the current web tree and run its suite in an isolated environment."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

WEB = Path(__file__).resolve().parents[2]
ROOT = WEB.parent
DEST = ROOT / "_scratch" / "l184-web-frozen-hq"
TEMP = ROOT / "_scratch" / "l184-hq-temp"
TREES = ("site_app", "tests", "scripts", "fixtures", "news_operator", "ops", "docs")
FILES = ("pyproject.toml", "uv.lock")
SAMPLE = Path("open_problem_db/public_export/sample_public_export_v0.jsonl")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(path: Path) -> dict[str, str]:
    return {
        p.relative_to(path).as_posix(): digest(p)
        for p in sorted(path.rglob("*"))
        if p.is_file() and not any(part in (".venv", "__pycache__", ".pytest_cache") for part in p.parts)
        and p.suffix != ".pyc"
    }


def main() -> None:
    if DEST.exists() or TEMP.exists():
        raise RuntimeError("Snapshot or temporary directory already exists")
    DEST.mkdir()
    TEMP.mkdir()
    frozen = DEST / "community-web"
    frozen.mkdir()
    before = {name: tree(WEB / name) for name in TREES}
    before_files = {name: digest(WEB / name) for name in FILES}
    source_sample = (ROOT / SAMPLE).resolve(strict=True)
    sample_hash = digest(source_sample)
    for name in TREES:
        shutil.copytree(WEB / name, frozen / name,
                        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "*.pyc"))
    for name in FILES:
        shutil.copy2(WEB / name, frozen / name)
    sample = DEST / SAMPLE
    sample.parent.mkdir(parents=True)
    shutil.copy2(source_sample, sample)
    if (any(tree(WEB / name) != before[name] or tree(frozen / name) != before[name] for name in TREES)
            or any(digest(WEB / name) != before_files[name] or digest(frozen / name) != before_files[name]
                   for name in FILES)
            or digest(source_sample) != sample_hash or digest(sample) != sample_hash):
        raise RuntimeError("Source or fixture changed while copying; do not use snapshot")

    system = TEMP / "system"
    system.mkdir()
    env = os.environ.copy()
    for key in list(env):
        if (key.startswith(("PILOT_", "PROBLEM_", "EDITORIAL_", "PUBLIC_RESEARCH_"))
                or key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT",
                           "COMMUNITY_DB", "SESSION_SECRET", "PUBLIC_ORIGIN", "SITE_ENV", "DEMO_FIXTURES")):
            env.pop(key, None)
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               TEMP=str(system), TMP=str(system))
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required")
    with (DEST / "setup.log").open("x", encoding="utf-8") as log:
        subprocess.run([uv, "sync", "--locked", "--offline", "--python", sys.executable],
                       cwd=frozen, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    python = frozen / ".venv" / "Scripts" / "python.exe"
    with (DEST / "preflight.log").open("x", encoding="utf-8") as log:
        subprocess.run([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        "tests/test_research_release_check_l188.py"], cwd=frozen, env=env,
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    expected = tree(frozen)
    (DEST / "manifest-before.json").write_text(
        json.dumps({"files": expected, "sample_sha256": sample_hash}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    started = time.monotonic()
    with (DEST / "pytest.log").open("x", encoding="utf-8") as log:
        result = subprocess.run([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                 "--basetemp", str(TEMP / "pytest")],
                                cwd=frozen, env=env, stdout=log, stderr=subprocess.STDOUT)
    after = tree(frozen)
    sample_unchanged = sample.exists() and digest(sample) == sample_hash
    report = {
        "exit_code": result.returncode, "seconds": round(time.monotonic() - started, 2),
        "snapshot_unchanged": after == expected, "external_fixture_unchanged": sample_unchanged,
        "before_count": len(expected), "after_count": len(after), "snapshot": str(DEST),
        "temp": str(TEMP),
    }
    (DEST / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)
    if result.returncode or after != expected or not sample_unchanged:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
