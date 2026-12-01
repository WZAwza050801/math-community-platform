"""Check that a Python environment imports the intended release from any directory."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROBE = '''import json, site_app, site_app.problem_editorial_latex as latex
from site_app.research_aux_math_l188 import renderer_sha256
print(json.dumps({"package":site_app.__file__,"latex":latex.__file__,"renderer_sha256":renderer_sha256()}))'''


def check(interpreter: Path, release: Path) -> dict:
    # A venv's Python is often a symlink; resolving it would run the system Python
    # and discard the virtual environment being checked.
    interpreter = Path(os.path.abspath(interpreter))
    if not interpreter.is_file():
        raise ValueError('Python interpreter does not exist')
    release = release.resolve(strict=True)
    expected = {'package': (release / 'site_app' / '__init__.py').resolve(strict=True),
                'latex': (release / 'site_app' / 'problem_editorial_latex.py').resolve(strict=True)}
    with tempfile.TemporaryDirectory(prefix='l188-release-check-') as outside:
        proc = subprocess.run([str(interpreter), '-I', '-c', PROBE], cwd=outside,
                              capture_output=True, text=True, encoding='utf-8', timeout=30, check=True)
    value = json.loads(proc.stdout)
    if not isinstance(value, dict) or any(not isinstance(value.get(k), str) or Path(value[k]).resolve() != path
                                          for k, path in expected.items()):
        raise ValueError('Python environment imports a different release')
    if not isinstance(value.get('renderer_sha256'), str) or len(value['renderer_sha256']) != 64:
        raise ValueError('Renderer identity is unavailable')
    return {'release': str(release), 'renderer_sha256': value['renderer_sha256']}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--python', type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    print(json.dumps(check(args.python, args.release)))


if __name__ == '__main__':
    main()
