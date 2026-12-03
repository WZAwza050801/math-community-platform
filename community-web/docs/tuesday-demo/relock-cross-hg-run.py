"""Run synthetic v6-to-client checks without writing to the original projects."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

docs = Path(__file__).resolve().parent
root = docs.parents[2]
old_app = root / "_scratch/l184-v6-cross-client-v1/flutter"
original_app = root / "community-mobile/app"
mini = root / "community-mobile/miniprogram"
saved = json.loads((old_app.parent / "app-source-hashes.json").read_text(encoding="utf-8"))
result_file = docs / ("relock-cross-hg-result-" + (sys.argv[1] if len(sys.argv) > 1 else "latest") + ".json")
if len(sys.argv) > 2 or (len(sys.argv) > 1 and not sys.argv[1].isalnum()):
    raise ValueError("Optional result suffix must be alphanumeric")
if result_file.exists():
    raise RuntimeError("Refusing to overwrite previous result")


def digest(path):
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(path.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


def run(args, cwd, env, timeout=300):
    print("RUN", args[0], *args[1:], flush=True)
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    print(proc.stdout, end="", flush=True)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr, flush=True)
    if proc.returncode:
        raise RuntimeError(f"Command failed with exit code {proc.returncode}")
    return proc.stdout


names = ("lib", "assets", "pubspec.yaml", "pubspec.lock", "analysis_options.yaml")
for name in names:
    if digest(old_app / name) != saved[name]:
        raise RuntimeError(f"Existing isolated old App differs from recorded source: {name}")
original_before = {name: digest(original_app / name) for name in names}
mini_before = {name: digest(mini / name) for name in ("utils", "vendor")}
env = os.environ.copy()
env.update(
    CI="true",
    FLUTTER_SUPPRESS_ANALYTICS="true",
    PUB_HOSTED_URL="https://pub.flutter-io.cn",
    FLUTTER_STORAGE_BASE_URL="https://storage.flutter-io.cn",
    PYTHONDONTWRITEBYTECODE="1",
)
with tempfile.TemporaryDirectory(prefix="math-relock-hg-") as temp:
    directory = Path(temp)
    app = directory / "app"
    app.mkdir()
    for name in names:
        source = old_app / name
        target = app / name
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    (app / "test").mkdir()
    shutil.copy2(docs / "relock-cross-hg-app-test.dart", app / "test/relock_cross_hg_test.dart")
    capture = str(docs / "relock-cross-hg-capture.py")
    python = str(root / "_scratch/l184-web-frozen-v6/community-web/.venv/Scripts/python.exe")
    run([python, capture, str(directory)], root, env)
    fixture = directory / "fixtures.json"
    shutil.copy2(fixture, app / "fixtures.json")
    mini_output = run([r"C:\DevToolchain\Node22\node.exe", str(docs / "relock-cross-hg-mini.cjs"), str(fixture)], root, env)
    flutter = r"C:\DevToolchain\Flutter\bin\flutter.bat"
    run([flutter, "pub", "get", "--offline", "--enforce-lockfile"], app, env)
    flutter_output = run([flutter, "test", "--no-pub", "--concurrency=1", "--reporter", "expanded",
                          "test/relock_cross_hg_test.dart"], app, env)
    for name in names:
        if digest(app / name) != saved[name] or digest(old_app / name) != saved[name]:
            raise RuntimeError(f"Old App source changed: {name}")
    if original_before != {name: digest(original_app / name) for name in names}:
        raise RuntimeError("Original App source changed during test")
    if mini_before != {name: digest(mini / name) for name in ("utils", "vendor")}:
        raise RuntimeError("Mini-program source changed during test")
    result = {
        "source": "v6 frozen TestClient; isolated synthetic SQLite",
        "stages": json.loads(mini_output),
        "fixtures_sha256": digest(fixture),
        "old_app_manifest_sha256": digest(old_app.parent / "app-source-hashes.json"),
        "original_app_matches_old_copy": original_before == {name: saved[name] for name in names},
        "original_app_unchanged": True,
        "mini_utils_vendor_unchanged": True,
        "flutter_output": flutter_output,
    }
    with result_file.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
print(f"PASS; result saved: {result_file}")
