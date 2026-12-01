import importlib.util
import sqlite3
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location('problem_assets_l188', Path(__file__).parents[1] / 'scripts/problem_assets_l188.py')
audit_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_module)


def database(path, ddl):
    with sqlite3.connect(path) as db:
        db.executescript(ddl)


def test_read_only_and_coverage_distinguishes_missing_from_zero(tmp_path):
    path = tmp_path / 'data.sqlite'
    database(path, "CREATE TABLE sample(value); INSERT INTO sample VALUES (NULL),(''),('[]'),(0),('x');")
    db = audit_module.open_readonly(path)
    try:
        assert audit_module.present(db, 'sample', 'value') == {'total': 5, 'present': 2, 'missing': 3}
        with pytest.raises(sqlite3.OperationalError):
            db.execute('DELETE FROM sample')
    finally:
        db.close()


def test_audit_reports_projection_drift_and_current_revision_only(tmp_path):
    source, site, drafts = [tmp_path / name for name in ('source.sqlite', 'site.sqlite', 'draft.sqlite')]
    database(source, '''
      CREATE TABLE canonical_problem(canonical_uid, rep_card_id, status, origin_arxiv_id, origin_year,
        msc_primary, msc_secondary, vitality_score, review_state);
      CREATE TABLE problems(id,canonical_uid,self_contained,arxiv_id,pub_year,paper_time_status,difficulty_hint,msc_primary,msc_secondary_json);
      CREATE TABLE papers(arxiv_id,title,authors_json,journal_name,crossref_doi,pub_year);
      CREATE TABLE status_event(source_arxiv_id,source_card_id,source_url,year,event_type);
      CREATE TABLE canonical_metric(canonical_uid,metric,visibility,computed_at);
      CREATE TABLE solver_attempt(canonical_uid);
      CREATE TABLE score_aggregates(canonical_uid);
      CREATE TABLE progress_verdict(id);
      CREATE TABLE paper_extra(arxiv_id);
      CREATE TABLE paper_cite_stats(arxiv_id);
      CREATE TABLE citations(cited_doi);
      CREATE TABLE objective_feature_snapshots(canonical_uid);
      CREATE TABLE engine_skill(engine);
      CREATE TABLE external_card_meta(source_dataset,source_id,source_url,license,difficulty_prior);
      CREATE TABLE canonical_statement(canonical_uid);
      CREATE TABLE msc_code(code);
      INSERT INTO canonical_problem VALUES('uid1','card1','open',NULL,NULL,NULL,NULL,NULL,'draft');
      INSERT INTO problems VALUES('card1','uid1','original',NULL,NULL,'open',NULL,'14A05',NULL);
      INSERT INTO problems VALUES('orphan',NULL,'orphan',NULL,NULL,'open',NULL,NULL,NULL);
    ''')
    database(site, '''
      CREATE TABLE problems(problem_uid,statement);
      CREATE TABLE research_cards(id,canonical_uid);
      CREATE TABLE research_events(id);
      CREATE TABLE sources(id);
      INSERT INTO problems VALUES('uid1','different');
      INSERT INTO research_cards VALUES('card1','uid1'),('orphan',NULL);
    ''')
    h = audit_module.hashlib.sha256(b'different').hexdigest()
    database(drafts, f'''
      CREATE TABLE editorial(uid,source_hash,draft_source_hash,in_source,revision,status,markdown);
      CREATE TABLE editorial_history(uid);
      CREATE TABLE editorial_math_audit(uid,revision,fallbacks,warning);
      CREATE TABLE editorial_machine_review(uid,revision,verdict);
      INSERT INTO editorial VALUES('uid1','{h}','{h}',1,2,'pending_review','draft');
      INSERT INTO editorial_math_audit VALUES('uid1',1,5,1),('uid1',2,0,0);
      INSERT INTO editorial_machine_review VALUES('uid1',2,'needs_revision'),('uid1',2,'needs_revision');
    ''')
    result = audit_module.audit(source, site, drafts)
    assert result['counts']['unlinked_cards'] == 1
    assert result['coverage']['representative_card.msc_primary']['present'] == 1
    assert result['counts']['representative_msc_without_local_name'] == 1
    assert result['counts']['representative_difficulty_unknown'] == 1
    assert result['alignment']['representative_statement_mismatches'] == 1
    assert result['alignment']['source_hash_mismatches'] == 0
    assert result['counts']['current_math_with_fallback_or_warning'] == 0
    assert result['counts']['machine_review_flagged_problems'] == 1
