import copy
import json
import sqlite3
import subprocess
import sys

import pytest

from test_research_metadata_l188 import make_snapshot
from test_research_source_macro_l188 import paper
from site_app.internal_archive_builder import build
from site_app.problem_editorial_store import digest, initialize as initialize_editorial, save_draft
from site_app.research_metadata_l188 import project
from site_app.research_review_l188 import initialize as initialize_reviews
from scripts.research_macro_scan_l188 import analyze
from scripts.research_macro_apply_l188 import apply, preview
from site_app.research_review_l188 import add as add_review


@pytest.fixture
def batch(tmp_path, monkeypatch):
    # Other tests in this fixture exercise write protections independently of
    # archive retrieval, which has its own end-to-end test below.
    from scripts import research_macro_apply_l188 as worker, research_macro_scan_l188 as scanner
    evidence = {'format': 'test-pinned-archive', 'version': 3}
    monkeypatch.setattr(scanner, 'cached_evidence', lambda *_: evidence)
    monkeypatch.setattr(worker, 'cached_evidence', lambda *_: evidence)
    source, site, editorial, metadata, reviews = [tmp_path / name for name in
        ('source.sqlite', 'site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite')]
    cache = tmp_path / 'cache'
    cache.mkdir()
    (cache / '2401.00001.tex').write_text(paper(r'\newcommand{\A}{\mathfrak{A}}'), encoding='utf-8')
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript(r'''
          CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict);
          CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);
          INSERT INTO canonical_problem(canonical_uid,rep_card_id,status,msc_primary) VALUES('p2','c2','open','14A05');
          INSERT INTO problems(id,canonical_uid,self_contained,arxiv_id) VALUES('c2','p2','Second $\A$.','2401.00001');
          UPDATE problems SET self_contained='First $\A$.', arxiv_id='2401.00001' WHERE id='c1';
          INSERT INTO papers(arxiv_id,title) VALUES('2401.00001','A source paper');
        ''')
    build(source, site)
    project(source, metadata)
    initialize_editorial(site, editorial)
    initialize_reviews(reviews)
    for uid, statement in [('p1', r'First $\A$.'), ('p2', r'Second $\A$.')]:
        save_draft(editorial, uid, digest(statement), uid,
                   '<!-- problem-markdown-v1 -->\n## ' + uid + '\n\n' + statement, json.dumps({'kind': 'machine_rewrite'}), status='pending_review')
    with sqlite3.connect(editorial) as db:
        for uid in ('p1', 'p2'):
            db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,1,0,1,1)', (uid,))
        db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                    VALUES('p1',1,?,'review-model','needs_revision','Check the claim.','{}')''', (digest(r'First $\A$.'),))
    report = analyze(site, editorial, cache)
    assert len(report['candidates']) == 2
    return site, editorial, metadata, reviews, cache, report


def test_macro_preview_accepts_verified_newline_repair_history(batch):
    site, editorial, metadata, reviews, cache, report = batch
    provenance = json.dumps({'kind': 'l188_machine_newline_escape_repair'})
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET provenance=? WHERE uid='p1'", (provenance,))
        db.execute("UPDATE editorial_history SET provenance=? WHERE uid='p1'", (provenance,))
    assert preview(report, site, editorial, cache, reviews)['ready'] == 2


def test_macro_batch_does_not_launder_damaged_machine_drafts(batch, monkeypatch):
    from scripts import research_macro_scan_l188 as scanner
    site, editorial, metadata, reviews, cache, _ = batch
    with sqlite3.connect(editorial) as db:
        old = db.execute("SELECT markdown FROM editorial WHERE uid='p1'").fetchone()[0]
        damaged = old + ' bad\x08symbol'
        db.execute("UPDATE editorial SET markdown=? WHERE uid='p1'", (damaged,))
        db.execute("UPDATE editorial_history SET markdown=? WHERE uid='p1'", (damaged,))
    report = scanner.analyze(site, editorial, cache)
    assert [x['uid'] for x in report['candidates']] == ['p2']
    with monkeypatch.context() as mocked:
        mocked.setattr(scanner, 'has_damaging_control', lambda _: False)
        unsafe = scanner.analyze(site, editorial, cache)
    assert any(x['uid'] == 'p1' for x in unsafe['candidates'])
    with pytest.raises(ValueError, match='Damaged draft'):
        preview(unsafe, site, editorial, cache, reviews)


def test_macro_batch_preserves_history_review_and_replays(tmp_path, batch):
    site, editorial, metadata, reviews, cache, report = batch
    assert preview(report, site, editorial, cache)['ready'] == 2
    result = apply(report, site, editorial, metadata, reviews, cache, tmp_path / 'backup')
    assert result['applied'] == 2 and result['already_applied'] == 0
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT revision,status FROM editorial WHERE uid='p1'").fetchone() == (2, 'pending_review')
        assert db.execute("SELECT count(*) FROM editorial_history WHERE uid='p1'").fetchone()[0] == 2
        note = db.execute("SELECT verdict,notes FROM editorial_machine_review WHERE uid='p1' AND revision=2").fetchone()
        assert note[0] == 'needs_revision' and '第 1 版' in note[1] and 'Check the claim.' in note[1]
        assert db.execute("SELECT fallbacks FROM editorial_math_audit WHERE uid='p1' AND revision=2").fetchone()[0] == 0
    with sqlite3.connect(site) as db:
        assert db.execute("SELECT statement FROM problems WHERE problem_uid='p1'").fetchone()[0] == r'First $\A$.'
    assert (tmp_path / 'backup' / 'manifest.json').is_file()
    replay = apply(report, site, editorial, metadata, reviews, cache, tmp_path / 'replay-backup')
    assert replay['applied'] == 0 and replay['already_applied'] == 2


def test_source_specific_sphere_macro_is_verified_and_repaired(tmp_path, batch):
    site, editorial, metadata, reviews, cache, _ = batch
    statement = r'First $\S^n$.'
    draft = '<!-- problem-markdown-v1 -->\n## p1\n\n' + statement
    sha = digest(statement)
    (cache / '2401.00001.tex').write_text(paper(r'\renewcommand{\S}{\mathbb{S}}'), encoding='utf-8')
    with sqlite3.connect(site) as db:
        db.execute("UPDATE problems SET statement=? WHERE problem_uid='p1'", (statement,))
        db.execute("UPDATE research_cards SET statement=? WHERE id='c1'", (statement,))
    with sqlite3.connect(metadata) as db:
        db.execute("UPDATE source_statement_hash SET sha256=? WHERE canonical_uid='p1'", (sha,))
        db.execute("UPDATE card_statement_hash SET sha256=? WHERE card_id='c1'", (sha,))
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=? WHERE uid='p1'", (sha, sha, draft))
        db.execute("UPDATE editorial_history SET source_hash=?,markdown=? WHERE uid='p1'", (sha, draft))
        db.execute("UPDATE editorial_machine_review SET source_hash=? WHERE uid='p1'", (sha,))
    report = analyze(site, editorial, cache)
    assert [item['uid'] for item in report['candidates']] == ['p1']
    assert report['candidates'][0]['definitions'] == {r'\S': r'{\mathbb{S}}'}
    assert apply(report, site, editorial, metadata, reviews, cache, tmp_path/'sphere-backup')['applied'] == 1
    with sqlite3.connect(editorial) as db:
        current = db.execute("SELECT markdown FROM editorial WHERE uid='p1'").fetchone()[0]
        assert r'$ {\mathbb{S}}' not in current
        assert r'${\mathbb{S}}^n$' in current
        assert db.execute("SELECT verdict FROM editorial_machine_review WHERE uid='p1' AND revision=2").fetchone() == ('needs_revision',)
    assert preview(report, site, editorial, cache)['already_applied'] == 1


def test_macro_batch_rejects_tampering_without_partial_updates(tmp_path, batch):
    site, editorial, metadata, reviews, cache, report = batch
    bad = copy.deepcopy(report)
    bad['candidates'][1]['candidate_sha256'] = '0' * 64
    with pytest.raises(ValueError, match='[Cc]andidate'):
        apply(bad, site, editorial, metadata, reviews, cache, tmp_path / 'failed-backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT DISTINCT revision FROM editorial ORDER BY revision').fetchall() == [(1,)]
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone()[0] == 2
    (cache / '2401.00001.tex').write_text('changed paper', encoding='utf-8')
    with pytest.raises(ValueError, match='paper'):
        preview(report, site, editorial, cache)


def test_macro_batch_rolls_back_when_a_later_write_fails(tmp_path, batch):
    site, editorial, metadata, reviews, cache, report = batch
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TRIGGER reject_second BEFORE UPDATE ON editorial WHEN NEW.uid='p2'
                      BEGIN SELECT RAISE(ABORT,'injected failure'); END''')
    with pytest.raises(sqlite3.IntegrityError, match='injected failure'):
        apply(report, site, editorial, metadata, reviews, cache, tmp_path / 'before-failure')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT DISTINCT revision FROM editorial ORDER BY revision').fetchall() == [(1,)]
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone()[0] == 2
        assert db.execute('SELECT count(*) FROM editorial_math_audit WHERE revision=2').fetchone()[0] == 0
    assert (tmp_path / 'before-failure' / 'manifest.json').is_file()


def test_macro_batch_rejects_manual_history_and_changed_title(batch):
    site, editorial, _, _, cache, report = batch
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial_history SET status='draft' WHERE uid='p1' AND revision=1")
    with pytest.raises(ValueError):
        preview(report, site, editorial, cache)
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial_history SET status='pending_review' WHERE uid='p1' AND revision=1")
        db.execute("UPDATE editorial SET title='User-edited title' WHERE uid='p1'")
    with pytest.raises(ValueError):
        preview(report, site, editorial, cache)


def test_macro_batch_rejects_existing_or_new_human_review(batch, tmp_path, monkeypatch):
    import scripts.research_macro_apply_l188 as worker
    site, editorial, metadata, reviews, cache, report = batch
    def review():
        add_review(reviews, 'p1', 'teacher', 'a' * 20, 'comment', 'Please check.', digest(r'First $\A$.'), 1)
    review()
    with pytest.raises(ValueError, match='review'):
        preview(report, site, editorial, cache, reviews)
    with pytest.raises(ValueError, match='review'):
        apply(report, site, editorial, metadata, reviews, cache, tmp_path/'reject')
    with sqlite3.connect(reviews) as db:
        db.execute('DELETE FROM research_reviews')
    real_backup = worker.backup
    def backup_then_review(*args):
        result = real_backup(*args)
        review()
        return result
    monkeypatch.setattr(worker, 'backup', backup_then_review)
    with pytest.raises(ValueError, match='review'):
        apply(report, site, editorial, metadata, reviews, cache, tmp_path/'race')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT DISTINCT revision FROM editorial').fetchall() == [(1,)]


def test_macro_batch_rejects_versioned_link_without_versioned_cache(batch):
    site, editorial, _, _, cache, report = batch
    forged = copy.deepcopy(report)
    item = next(x for x in forged['candidates'] if x['uid'] == 'p1')
    item['arxiv'] += 'v2'
    with sqlite3.connect(site) as db:
        db.execute("UPDATE sources SET href=href || 'v2' WHERE problem_uid='p1'")
    with pytest.raises(ValueError):
        preview(forged, site, editorial, cache)
    assert all(x['uid'] != 'p1' for x in analyze(site, editorial, cache)['candidates'])


def test_macro_batch_accepts_known_automatic_revision(batch):
    site, editorial, _, _, cache, report = batch
    automatic = json.dumps({'kind': 'l188_canonical_ascii_math_v1'})
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET provenance=? WHERE uid='p1'", (automatic,))
        db.execute("UPDATE editorial_history SET provenance=? WHERE uid='p1' AND revision=1", (automatic,))
    assert preview(report, site, editorial, cache)['ready'] == 2


def test_macro_scan_cli_requires_current_body_audit(batch, tmp_path):
    site, editorial, _, _, cache, _ = batch
    result = subprocess.run([sys.executable, '-m', 'scripts.research_macro_scan_l188', '--site', str(site),
                             '--editorial', str(editorial), '--cache', str(cache), '--report', str(tmp_path/'out.json')],
                            capture_output=True, text=True)
    assert result.returncode != 0 and '--body-audit' in result.stderr


def test_recovered_source_version_is_bound_and_tampering_rejected(batch, tmp_path, monkeypatch):
    from scripts.research_arxiv_source_recovery_l188 import recover
    from scripts.research_arxiv_source_recovery_l188 import cached_evidence
    from scripts import research_macro_apply_l188 as worker, research_macro_scan_l188 as scanner
    monkeypatch.setattr(scanner, 'cached_evidence', cached_evidence)
    monkeypatch.setattr(worker, 'cached_evidence', cached_evidence)
    from test_research_arxiv_source_recovery_l188 import archive
    site, editorial, metadata_db, reviews, legacy_cache, _ = batch
    metadata, ids, cache = tmp_path/'metadata.xml', tmp_path/'ids.json', tmp_path/'recovered'
    metadata.write_bytes(b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2401.00001v3</id><updated>2024-01-01T00:00:00Z</updated></entry></feed>')
    ids.write_text(json.dumps(['2401.00001']), encoding='utf-8')
    payload = archive([('main.tex', (legacy_cache/'2401.00001.tex').read_bytes(), 'file')])

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def geturl(self): return 'https://arxiv.org/src/2401.00001v3'
        def read(self, limit): return payload

    monkeypatch.setattr('urllib.request.urlopen', lambda *args, **kwargs: Response())
    recover(metadata, ids, cache)
    assert analyze(site, editorial, legacy_cache, require_source_manifest=True)['candidates'] == []
    report = analyze(site, editorial, cache, require_source_manifest=True)
    assert len(report['candidates']) == 2 and report['candidates'][0]['paper_evidence']['version'] == 3
    assert preview(report, site, editorial, cache)['ready'] == 2
    assert apply(report, site, editorial, metadata_db, reviews, cache, tmp_path/'recovered-backup')['applied'] == 2
    with sqlite3.connect(editorial) as db:
        provenance = json.loads(db.execute("SELECT provenance FROM editorial WHERE uid='p1'").fetchone()[0])
        assert provenance['paper_evidence']['version'] == 3
    assert preview(report, site, editorial, cache)['already_applied'] == 2
    (cache/'2401.00001.archive').write_bytes(payload + b'tampered')
    with pytest.raises(ValueError):
        preview(report, site, editorial, cache)


def test_unverified_legacy_cache_cannot_be_written(batch, tmp_path, monkeypatch):
    from scripts import research_macro_apply_l188 as worker, research_macro_scan_l188 as scanner
    site, editorial, metadata, reviews, cache, report = batch
    for item in report['candidates']:
        item.pop('paper_evidence', None)
    monkeypatch.setattr(scanner, 'cached_evidence', lambda *_: None)
    monkeypatch.setattr(worker, 'cached_evidence', lambda *_: None)
    assert analyze(site, editorial, cache, require_source_manifest=True)['candidates'] == []
    assert len(analyze(site, editorial, cache)['candidates']) == 2  # read-only investigation
    with pytest.raises(ValueError, match='fixed-version source archive required'):
        apply(report, site, editorial, metadata, reviews, cache, tmp_path/'must-not-write')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT DISTINCT revision FROM editorial').fetchall() == [(1,)]


def test_legacy_applied_report_can_replay_without_a_new_revision(batch, tmp_path, monkeypatch):
    from scripts import research_macro_apply_l188 as worker, research_macro_scan_l188 as scanner
    site, editorial, metadata, reviews, cache, report = batch
    assert apply(report, site, editorial, metadata, reviews, cache, tmp_path/'first')['applied'] == 2
    with sqlite3.connect(editorial) as db:
        for uid, raw in db.execute('SELECT uid,provenance FROM editorial').fetchall():
            p = json.loads(raw)
            p.pop('paper_evidence')
            raw = json.dumps(p, ensure_ascii=True, sort_keys=True)
            db.execute('UPDATE editorial SET provenance=? WHERE uid=?', (raw, uid))
            db.execute('UPDATE editorial_history SET provenance=? WHERE uid=? AND revision=2', (raw, uid))
    for item in report['candidates']:
        item.pop('paper_evidence')
    monkeypatch.setattr(scanner, 'cached_evidence', lambda *_: None)
    monkeypatch.setattr(worker, 'cached_evidence', lambda *_: None)
    assert apply(report, site, editorial, metadata, reviews, cache, tmp_path/'replay') == {'applied': 0, 'already_applied': 2, 'backup_dir': str(tmp_path/'replay')}


def test_cli_report_rejects_unverified_cache(batch, tmp_path, monkeypatch):
    from scripts import research_macro_scan_l188 as scanner
    from scripts.research_body_math_scan_l188 import scan
    site, editorial, _, _, cache, _ = batch
    monkeypatch.setattr(scanner, 'cached_evidence', lambda *_: None)
    body, report = tmp_path/'body.sqlite', tmp_path/'report.json'
    scan(site, editorial, body)
    monkeypatch.setattr(sys, 'argv', ['scanner', '--site', str(site), '--editorial', str(editorial),
        '--cache', str(cache), '--body-audit', str(body), '--report', str(report)])
    scanner.main()
    assert json.loads(report.read_text(encoding='utf-8'))['candidates'] == []
