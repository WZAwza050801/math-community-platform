import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.research_release_check_l188 import check


def test_current_environment_imports_current_release():
    release = Path(__file__).resolve().parents[1]
    result = check(Path(sys.executable), release)
    assert Path(result['release']) == release and len(result['renderer_sha256']) == 64


def test_old_editable_install_is_rejected(tmp_path, monkeypatch):
    release = tmp_path / 'new'
    (release / 'site_app').mkdir(parents=True)
    for name in ('__init__.py', 'problem_editorial_latex.py'):
        (release / 'site_app' / name).write_text('', encoding='utf8')
    stale = {'package': str(tmp_path / 'old' / 'site_app' / '__init__.py'),
             'latex': str(tmp_path / 'old' / 'site_app' / 'problem_editorial_latex.py'),
             'renderer_sha256': 'a' * 64}
    def fake_run(args, **kwargs):
        assert args[1] == '-I' and kwargs['cwd'] != str(release)
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(stale), stderr='')
    monkeypatch.setattr(subprocess, 'run', fake_run)
    with pytest.raises(ValueError, match='different release'):
        check(Path(sys.executable), release)


def test_python_symlink_is_not_resolved_away(tmp_path, monkeypatch):
    release = tmp_path / 'release'
    (release / 'site_app').mkdir(parents=True)
    for name in ('__init__.py', 'problem_editorial_latex.py'):
        (release / 'site_app' / name).write_text('', encoding='utf8')
    interpreter = tmp_path / 'venv-python'
    try:
        interpreter.symlink_to(sys.executable)
    except OSError:
        pytest.skip('Creating a symlink is not permitted on this system')
    found = {'package': str(release / 'site_app' / '__init__.py'),
             'latex': str(release / 'site_app' / 'problem_editorial_latex.py'),
             'renderer_sha256': 'a' * 64}
    def fake_run(args, **kwargs):
        assert Path(args[0]) == interpreter and Path(args[0]) != interpreter.resolve()
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(found), stderr='')
    monkeypatch.setattr(subprocess, 'run', fake_run)
    assert Path(check(interpreter, release)['release']) == release
