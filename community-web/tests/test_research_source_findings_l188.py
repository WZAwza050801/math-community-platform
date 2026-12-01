import hashlib
import json
import sqlite3

import pytest

from site_app.research_source_findings_l188 import current_findings, has_unpinned_macro_history, record


def _fixture(tmp_path):
    site, editorial, paper = [tmp_path / name for name in ('site.sqlite', 'editorial.sqlite', 'paper.tex')]
    paper.write_text('A source passage.', encoding='utf-8')
    source = 'A mathematical source statement.'
    source_hash = hashlib.sha256(source.encode()).hexdigest()
    paper_hash = hashlib.sha256(paper.read_bytes()).hexdigest()
    with sqlite3.connect(site) as db:
        db.executescript('''CREATE TABLE problems(problem_uid TEXT PRIMARY KEY,statement TEXT);
            CREATE TABLE sources(problem_uid TEXT,href TEXT);
            INSERT INTO problems VALUES('p1','A mathematical source statement.');
            INSERT INTO sources VALUES('p1','https://arxiv.org/abs/math/9609207');''')
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TABLE editorial(uid TEXT PRIMARY KEY,source_hash TEXT,draft_source_hash TEXT,
                    revision INTEGER,in_source INTEGER,markdown TEXT)''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?)', ('p1', source_hash, source_hash, 2, 1, 'Draft'))
    return site, editorial, paper, source, source_hash, paper_hash


def test_finding_is_version_bound_and_idempotent(tmp_path):
    site, editorial, paper, source, source_hash, paper_hash = _fixture(tmp_path)
    assert current_findings(editorial, 'p1', source) == []
    args = (site, editorial, 'p1', 2, source_hash, 'math/9609207', paper, paper_hash, 'Chapter 2', 'Possible conflict.')
    assert record(*args) is True
    assert record(*args) is False
    assert current_findings(editorial, 'p1', source)[0]['summary'] == 'Possible conflict.'
    assert current_findings(editorial, 'p1', source + ' changed') == []
    with pytest.raises(ValueError, match='different finding'):
        record(*args[:-1], 'Another finding.')
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET revision=3 WHERE uid=?', ('p1',))
    stale = current_findings(editorial, 'p1', source)
    assert len(stale) == 1 and stale[0]['stale'] and stale[0]['revision'] == 2
    with pytest.raises(ValueError, match='revision'):
        record(*args)


def test_finding_rejects_unmatched_evidence_and_does_not_create_tables(tmp_path):
    site, editorial, paper, source, source_hash, paper_hash = _fixture(tmp_path)
    with pytest.raises(ValueError, match='paper hash'):
        record(site, editorial, 'p1', 2, source_hash, 'math/9609207', paper, 'f' * 64, 'Chapter 2', 'Possible conflict.')
    with pytest.raises(ValueError, match='paper link'):
        record(site, editorial, 'p1', 2, source_hash, '0000.00000', paper, paper_hash, 'Chapter 2', 'Possible conflict.')
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT 1 FROM sqlite_master WHERE name='editorial_source_findings'").fetchone() is None


def test_unpinned_macro_history_tracks_current_source_and_restore(tmp_path):
    _, editorial, _, source, source_hash, _ = _fixture(tmp_path)
    with sqlite3.connect(editorial) as db:
        db.execute('ALTER TABLE editorial ADD COLUMN provenance TEXT')
        db.execute('CREATE TABLE editorial_history(uid TEXT, revision INTEGER, source_hash TEXT, markdown TEXT, provenance TEXT)')
        first = json.dumps({'kind':'source_macro_exact_l187'})
        last = json.dumps({'kind':'l188_machine_paragraph_boundaries_v1'})
        db.execute('UPDATE editorial SET provenance=?', (last,))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?)', ('p1',1,source_hash,'Earlier',first))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?)', ('p1',2,source_hash,'Draft',last))
    assert has_unpinned_macro_history(editorial, 'p1', source)
    assert not has_unpinned_macro_history(editorial, 'p1', source+' changed')
    with sqlite3.connect(editorial) as db:
        restore = json.dumps({'kind':'l188_incomplete_macro_restore_v1'})
        db.execute('UPDATE editorial SET provenance=?', (restore,))
        db.execute('UPDATE editorial_history SET provenance=? WHERE revision=2', (restore,))
    assert not has_unpinned_macro_history(editorial, 'p1', source)
    with sqlite3.connect(editorial) as db:
        pinned = json.dumps({'kind':'source_macro_exact_l188_batch_v1', 'paper_evidence':{'format':'l188-arxiv-source-v1'}})
        db.execute('UPDATE editorial SET provenance=?', (pinned,))
        db.execute('UPDATE editorial_history SET provenance=? WHERE revision=2', (pinned,))
    # A pinned later revision does not clear the earlier unpinned one.
    assert has_unpinned_macro_history(editorial, 'p1', source)
    with sqlite3.connect(editorial) as db:
        db.execute('DELETE FROM editorial_history WHERE revision=1')
    assert not has_unpinned_macro_history(editorial, 'p1', source)
