import json
import sqlite3

import pytest

from scripts import research_text_escape_l188 as repair
from site_app.problem_editorial_store import digest
from test_research_candidate_apply_l188 import fixture


def setup_case(tmp_path):
    site, editorial, _ = fixture(tmp_path)
    with sqlite3.connect(tmp_path / 'r') as db:
        db.execute('CREATE TABLE research_reviews(uid TEXT)')
    old = '<!-- problem-markdown-v1 -->\n## Old\n\nThe value is $' + '\text{X}$.'
    provenance = json.dumps({'kind': 'machine_rewrite'})
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET markdown=?,provenance=? WHERE uid='p1'", (old, provenance))
        db.execute("UPDATE editorial_history SET markdown=?,provenance=? WHERE uid='p1' AND revision=1", (old, provenance))
    return site, editorial, old


def test_repairs_formula_and_retains_pending_history_and_old_findings(tmp_path, monkeypatch):
    site, editorial, old = setup_case(tmp_path)
    monkeypatch.setattr(repair, 'backup', lambda *args: None)
    report = repair.analyze(site, editorial, reviews=tmp_path/'r')
    assert report['examined'] == 1 and len(report['candidates']) == 1
    assert repair.preview(report, site, editorial, tmp_path/'r') == {'ready': 1, 'already_applied': 0}
    assert repair.apply(report, site, editorial, tmp_path/'m', tmp_path/'r', tmp_path/'backup')['applied'] == 1
    assert repair.preview(report, site, editorial, tmp_path/'r') == {'ready': 0, 'already_applied': 1}
    with sqlite3.connect(editorial) as db:
        rev, text, status, provenance = db.execute('SELECT revision,markdown,status,provenance FROM editorial').fetchone()
        assert rev == 2 and text == old.replace('\text{', r'\text{') and status == 'pending_review'
        assert json.loads(provenance)['kind'] == repair.KIND
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0] == old
        assert db.execute("SELECT verdict FROM editorial_machine_review WHERE revision=2").fetchone() == ('needs_revision',)


def test_refuses_code_prose_other_controls_and_marker():
    assert repair.proposal('p1', 1, 'Code: `' + '\text{x}`', 'Title') is None
    assert repair.proposal('p1', 1, 'Literal: ' + '\text{x}', 'Title') is None
    assert repair.proposal('p1', 1, '$' + '\text{x}$ and \x08', 'Title') is None
    assert repair.proposal('p1', 1, '$' + '\text{x}$ L188PROBETOKEN', 'Title') is None


def test_rejects_changed_source_title_and_renderer(tmp_path):
    site, editorial, _ = setup_case(tmp_path)
    report = repair.analyze(site, editorial, reviews=tmp_path/'r')
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET title='Changed' WHERE uid='p1'")
    with pytest.raises(ValueError, match='changed'):
        repair.preview(report, site, editorial, tmp_path/'r')
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET title='Old' WHERE uid='p1'")
    with sqlite3.connect(site) as db:
        db.execute("UPDATE problems SET statement='changed' WHERE problem_uid='p1'")
    with pytest.raises(ValueError, match='changed'):
        repair.preview(report, site, editorial, tmp_path/'r')
    report['renderer_sha256'] = 'stale'
    with pytest.raises(ValueError, match='stale'):
        repair.preview(report, site, editorial, tmp_path/'r')


def test_write_failure_rolls_back_all_changes(tmp_path, monkeypatch):
    site, editorial, old = setup_case(tmp_path)
    source_hash = digest('Another original.')
    with sqlite3.connect(site) as db:
        db.execute("INSERT INTO problems VALUES('p2','Another original.')")
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO editorial SELECT 'p2',revision,?,?,title,markdown,status,in_source,provenance FROM editorial WHERE uid='p1'", (source_hash, source_hash))
        db.execute("INSERT INTO editorial_history SELECT 'p2',revision,?,title,markdown,status,provenance FROM editorial_history WHERE uid='p1'", (source_hash,))
    report = repair.analyze(site, editorial, reviews=tmp_path/'r')
    assert len(report['candidates']) == 2
    monkeypatch.setattr(repair, 'backup', lambda *args: None)
    with sqlite3.connect(editorial) as db:
        db.execute("CREATE TRIGGER fail_history BEFORE INSERT ON editorial_history WHEN NEW.uid='p2' AND NEW.revision=2 BEGIN SELECT RAISE(ABORT,'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        repair.apply(report, site, editorial, tmp_path/'m', tmp_path/'r', tmp_path/'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM editorial ORDER BY uid').fetchall() == [(1, old), (1, old)]
        assert db.execute('SELECT count(*) FROM editorial_math_audit').fetchone()[0] == 0


def test_combined_controls_are_repaired_together_and_keep_history(tmp_path, monkeypatch):
    site, editorial, _ = setup_case(tmp_path)
    old = '<!-- problem-markdown-v1 -->\n## Old\n\nValue $' + '\x0crac{1}{2} + \x08ar{x} + \text{X}$.'
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET markdown=? WHERE uid='p1'", (old,))
        db.execute("UPDATE editorial_history SET markdown=? WHERE uid='p1' AND revision=1", (old,))
    monkeypatch.setattr(repair, 'backup', lambda *args: None)
    report = repair.analyze(site, editorial, profile='combined', reviews=tmp_path/'r')
    assert len(report['candidates']) == 1 and report['candidates'][0]['occurrences'] == 3
    assert repair.apply(report, site, editorial, tmp_path/'m', tmp_path/'r', tmp_path/'backup')['applied'] == 1
    assert repair.preview(report, site, editorial, tmp_path/'r') == {'ready': 0, 'already_applied': 1}
    with sqlite3.connect(editorial) as db:
        revision, text, status, provenance = db.execute('SELECT revision,markdown,status,provenance FROM editorial').fetchone()
        assert revision == 2 and status == 'pending_review'
        assert r'\frac{1}{2} + \bar{x} + \text{X}' in text
        assert json.loads(provenance)['operation'] == 'restore_known_control_escapes'
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0] == old
        assert db.execute('SELECT verdict FROM editorial_machine_review WHERE revision=2').fetchone() == ('needs_revision',)


def test_combined_controls_reject_ambiguous_contexts_and_unknown_commands():
    assert repair.proposal('p', 1, '$\x08igleq 5$', 'Title', profile='combined') is None
    assert repair.proposal('p', 1, 'Text \x0crac{1}{2}', 'Title', profile='combined') is None
    assert repair.proposal('p', 1, '`$\x0crac{1}{2}$`', 'Title', profile='combined') is None
    assert repair.proposal('p', 1, '$\x0crac{1}{2}$ \x08?', 'Title', profile='combined') is None
    assert repair.proposal('p', 1, '$\x0crac{\x08igl\x08ackslash \x08igr\x08ackslash pi}{2}$', 'Title', profile='combined') is None


def test_arrow_profile_requires_source_evidence_and_preserves_history(tmp_path, monkeypatch):
    site, editorial, _ = setup_case(tmp_path)
    source = 'A map f: A -> B.'
    broken = '<!-- problem-markdown-v1 -->\n## Old\n\nThe map $f: A \to B$.'
    with sqlite3.connect(site) as db:
        db.execute("UPDATE problems SET statement=? WHERE problem_uid='p1'", (source,))
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=? WHERE uid='p1'", (digest(source), digest(source), broken))
        db.execute("UPDATE editorial_history SET source_hash=?,markdown=? WHERE uid='p1' AND revision=1", (digest(source), broken))
    report = repair.analyze(site, editorial, profile='arrow', reviews=tmp_path/'r')
    assert len(report['candidates']) == 1
    monkeypatch.setattr(repair, 'backup', lambda *args: None)
    assert repair.apply(report, site, editorial, tmp_path/'m', tmp_path/'r', tmp_path/'backup')['applied'] == 1
    assert repair.preview(report, site, editorial, tmp_path/'r') == {'ready': 0, 'already_applied': 1}
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT markdown FROM editorial_history WHERE revision=1").fetchone()[0] == broken
        assert db.execute("SELECT markdown FROM editorial WHERE uid='p1'").fetchone()[0] == broken.replace('\to', r'\to')
    with sqlite3.connect(site) as db:
        db.execute("UPDATE problems SET statement='A map.' WHERE problem_uid='p1'")
    with pytest.raises(ValueError):
        repair.preview(report, site, editorial, tmp_path/'r')


def test_arrow_profile_rejects_prose_code_and_non_arrow_tabs(tmp_path):
    assert repair.proposal('p', 1, 'Text \to B.', 'Title', profile='arrow') is None
    assert repair.proposal('p', 1, '`$A \to B$`', 'Title', profile='arrow') is None
    assert repair.proposal('p', 1, '$A \tornado B$', 'Title', profile='arrow') is None
    site, editorial, _ = setup_case(tmp_path)
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET markdown=? WHERE uid='p1'", ('The map $A \to B$.',))
        db.execute("UPDATE editorial_history SET markdown=? WHERE uid='p1'", ('The map $A \to B$.',))
    assert repair.analyze(site, editorial, profile='arrow', reviews=tmp_path/'r')['candidates'] == []


def test_arrow_source_evidence_checks_both_count_and_source_notation():
    assert repair.source_supports_arrows('A -> B and C → D', '$A \to B$; $C \to D$')
    assert repair.source_supports_arrows(r'A \to B', '$A \to B$')
    assert not repair.source_supports_arrows('A -> B', '$A \to B$; $C \to D$')
    assert not repair.source_supports_arrows('A -> B', '$A \\to B$')
    assert not repair.source_supports_arrows('A -> B', '$A \to C$')
    assert not repair.source_supports_arrows('A -> B and C -> D', '$A \to D$')
    assert not repair.source_supports_arrows('G_k -> Z', '$A_k \to Z$')


def test_analysis_skips_human_reviews_and_manual_history(tmp_path):
    site, editorial, _ = setup_case(tmp_path)
    reviews = tmp_path / 'r'
    with sqlite3.connect(reviews) as db:
        db.execute("INSERT INTO research_reviews VALUES('p1')")
    assert not repair.analyze(site, editorial, reviews=reviews)['candidates']
    with sqlite3.connect(reviews) as db:
        db.execute('DELETE FROM research_reviews')
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','manual')", (digest('For n=2, is x positive?'),))
    assert not repair.analyze(site, editorial, reviews=reviews)['candidates']


def test_review_added_after_preview_or_backup_prevents_writes(tmp_path, monkeypatch):
    site, editorial, old = setup_case(tmp_path)
    reviews = tmp_path / 'r'
    report = repair.analyze(site, editorial, reviews=reviews)
    with sqlite3.connect(reviews) as db:
        db.execute("INSERT INTO research_reviews VALUES('p1')")
    with pytest.raises(ValueError, match='review'):
        repair.preview(report, site, editorial, reviews)
    with sqlite3.connect(reviews) as db:
        db.execute('DELETE FROM research_reviews')
    def add_review(*_):
        with sqlite3.connect(reviews) as db:
            db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(repair, 'backup', add_review)
    with pytest.raises(ValueError, match='review'):
        repair.apply(report, site, editorial, tmp_path/'m', reviews, tmp_path/'backup')
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM editorial').fetchone() == (1, old)
        assert db.execute('SELECT count(*) FROM editorial_history').fetchone() == (1,)


def test_newline_escape_requires_unique_source_context():
    source = 'The parameter ν is positive. The expression ∇(∂)(m_1) vanishes.'
    damaged = 'The parameter $\nu$ is positive. The expression $\nabla(∂)(m_1)$ vanishes.'
    assert repair.source_supports_newlines(source, damaged)
    assert not repair.source_supports_newlines(source.replace('ν', 'μ'), damaged)
    assert not repair.source_supports_newlines(source.replace('m_1', 'm_2'), damaged)
    assert not repair.source_supports_newlines('A line with u and no Greek symbol.', '$\nu$')


def test_newline_escape_repair_is_source_bound_and_preserves_history(tmp_path, monkeypatch):
    site, editorial, _ = setup_case(tmp_path)
    source = 'The parameter ν is positive. The expression ∇(∂)(m_1) vanishes.'
    broken = '<!-- problem-markdown-v1 -->\n## Old\n\nThe parameter $\nu$ is positive. The expression $\nabla(∂)(m_1)$ vanishes.'
    with sqlite3.connect(site) as db:
        db.execute("UPDATE problems SET statement=? WHERE problem_uid='p1'", (source,))
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=? WHERE uid='p1'", (digest(source), digest(source), broken))
        db.execute("UPDATE editorial_history SET source_hash=?,markdown=? WHERE uid='p1' AND revision=1", (digest(source), broken))
    report = repair.analyze(site, editorial, profile='newline', reviews=tmp_path/'r')
    assert len(report['candidates']) == 1 and report['candidates'][0]['occurrences'] == 2
    monkeypatch.setattr(repair, 'backup', lambda *args: None)
    assert repair.apply(report, site, editorial, tmp_path/'m', tmp_path/'r', tmp_path/'b')['applied'] == 1
    assert repair.preview(report, site, editorial, tmp_path/'r')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        current = db.execute('SELECT markdown FROM editorial').fetchone()[0]
        assert current == broken.replace('\nu', r'\nu').replace('\nabla', r'\nabla')
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0] == broken
