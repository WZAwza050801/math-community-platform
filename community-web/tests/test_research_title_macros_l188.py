import json
import sqlite3

import pytest

from site_app.problem_editorial_store import digest
from site_app import research_title_macros_l188 as helper


TITLE = r'Group $\Homeo(\D)$'
SOURCE = r'Let $\Homeo(\D)$ be the group.'
PROVENANCE = json.dumps({'kind': 'source_macro_exact_l188_batch_v1', 'arxiv': '2001.01792',
                         'paper_sha256': 'a' * 64,
                         'definitions': {r'\Homeo': r'\mathrm{Homeo}', r'\D': r'\mathbb{D}'}})
URLS = ['https://arxiv.org/abs/2001.01792']


@pytest.fixture
def audit(tmp_path, monkeypatch):
    path = tmp_path / 'audit.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?)', ('research-title-math-scan-l188-v1', 'renderer'))
        db.execute('''CREATE TABLE title_math_scan(uid TEXT,kind TEXT,revision INTEGER,source_hash TEXT,
                   title_sha256 TEXT,selected INTEGER,fallbacks INTEGER,errors_json TEXT)''')
        db.execute('INSERT INTO title_math_scan VALUES(?,?,?,?,?,?,?,?)',
                   ('p1', 'reading', 3, digest(SOURCE), digest(TITLE), 1, 1, json.dumps([r'$\Homeo(\D)$'])))
    monkeypatch.setattr(helper, 'renderer_sha256', lambda: 'renderer')
    return path


def get(audit, **changes):
    values = dict(audit=audit, uid='p1', revision=3, title=TITLE, statement=SOURCE,
                  provenance=PROVENANCE, source_urls=URLS)
    values.update(changes)
    return helper.title_macros(**values)


def test_current_source_backed_title_uses_only_its_recorded_macros(audit):
    assert get(audit) == {r'\Homeo': r'\mathrm{Homeo}', r'\D': r'\mathbb{D}'}


@pytest.mark.parametrize('changes', [
    {'uid': 'other'}, {'revision': 4}, {'title': TITLE + ' changed'},
    {'statement': SOURCE + ' changed'}, {'source_urls': []},
    {'source_urls': URLS + ['https://arxiv.org/abs/1901.00001']},
    {'provenance': '{}'}, {'provenance': '{invalid'},
])
def test_mismatched_source_revision_title_or_provenance_is_not_used(audit, changes):
    assert get(audit, **changes) == {}


def test_unsafe_or_unverified_macro_definitions_are_not_used(audit):
    data = json.loads(PROVENANCE)
    data['definitions'][r'\Homeo'] = r'\href{javascript:alert(1)}{x}'
    data['definitions'][r'\D'] = r'\input{private}'
    assert get(audit, provenance=json.dumps(data)) == {}


def test_changed_renderer_or_missing_audit_is_not_used(audit, monkeypatch):
    monkeypatch.setattr(helper, 'renderer_sha256', lambda: 'new renderer')
    assert get(audit) == {}
    assert get(audit.with_name('missing.sqlite')) == {}
