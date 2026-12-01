"""Copy the paused Flutter project to a new temp directory for read-only compatibility tests."""
import hashlib
import shutil
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[4]
source = root / 'community-mobile' / 'app'
target = Path(tempfile.gettempdir()).resolve() / 'community-l184-autolink-flutter-v1'
if not (source / 'lib' / 'read_path.dart').is_file() or target.exists():
    raise SystemExit('Expected the original App and a new isolated destination.')
shutil.copytree(source, target, ignore=shutil.ignore_patterns('build', '.dart_tool', '.git', '.gradle', '.idea', 'ephemeral'))
for relative in ('lib/read_path.dart', 'pubspec.yaml', 'pubspec.lock'):
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    if digest(source / relative) != digest(target / relative):
        raise SystemExit(f'Copied file mismatch: {relative}')
print('Read-only source copied to a new isolated Flutter directory.')
