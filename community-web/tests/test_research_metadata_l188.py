import json
import sqlite3

import pytest

from site_app.research_metadata_l188 import TABLES, project, read_card, read_problem


def make_snapshot(path):
    with sqlite3.connect(path) as db:
        for table, fields in TABLES.items():
            columns = ','.join(f'"{field}"' for field in fields)
            db.execute(f'CREATE TABLE "{table}" ({columns})')
        db.execute('ALTER TABLE problems ADD COLUMN self_contained TEXT')
        db.execute("INSERT INTO canonical_problem(canonical_uid,rep_card_id,status,msc_primary) VALUES ('p1','c1','open','14A05')")
        db.execute("INSERT INTO problems(id,canonical_uid,difficulty_hint,self_contained) VALUES ('c1','p1','hard','source text')")
        db.execute("INSERT INTO canonical_metric(canonical_uid,metric,value_text,visibility) VALUES ('p1','importance_band','I2','internal')")
        db.execute("CREATE TABLE private_notes (body TEXT)")
        db.execute("INSERT INTO private_notes VALUES ('do not export')")


def test_projection_is_reproducible_and_never_overwrites(tmp_path):
    source = tmp_path / 'source.sqlite'
    one, two = tmp_path / 'one.sqlite', tmp_path / 'two.sqlite'
    make_snapshot(source)
    dry_run = project(source)
    assert dry_run['tables']['canonical_problem'] == 1
    assert not one.exists()
    first = project(source, one)
    second = project(source, two)
    assert first['tables'] == second['tables']
    item = read_problem(one, 'p1', 'c1', 'source text')
    assert item['difficulty_hint'] == 'hard'
    assert item['metrics'][0]['visibility'] == 'internal'
    assert read_problem(one, 'p1', 'other-card', 'source text') is None
    assert read_problem(one, 'p1', 'c1', 'modified source') is None
    assert read_card(one, 'c1', 'p1', 'source text')['difficulty_hint'] == 'hard'
    assert read_card(one, 'c1', None, 'source text') is None
    assert read_card(one, 'c1', 'p1', 'modified source') is None
    with sqlite3.connect(one) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('SELECT canonical_uid,metric,visibility FROM canonical_metric').fetchall() == [('p1', 'importance_band', 'internal')]
        assert db.execute('SELECT canonical_uid,card_id,length(sha256) FROM source_statement_hash').fetchall() == [('p1','c1',64)]
        assert db.execute("SELECT count(*) FROM sqlite_master WHERE name='private_notes'").fetchone()[0] == 0
        assert json.loads(db.execute('SELECT manifest_json FROM projection_manifest').fetchone()[0]) == first
    before = one.read_bytes()
    with pytest.raises(FileExistsError):
        project(source, one)
    assert one.read_bytes() == before
    with sqlite3.connect(source) as db:
        assert db.execute('SELECT body FROM private_notes').fetchone()[0] == 'do not export'


def test_invalid_source_does_not_create_output(tmp_path):
    source, output = tmp_path / 'incomplete.sqlite', tmp_path / 'output.sqlite'
    with sqlite3.connect(source) as db:
        db.execute('CREATE TABLE unrelated(id)')
    with pytest.raises(ValueError, match='Missing required source fields'):
        project(source, output)
    assert not output.exists()


def test_missing_exact_msc_name_falls_back_to_labeled_branch(tmp_path):
    source, output = tmp_path / 'source.sqlite', tmp_path / 'output.sqlite'
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.execute("UPDATE problems SET msc_primary='53C44' WHERE id='c1'")
        db.execute("INSERT INTO msc_branch(code,name_zh,name_en) VALUES('53','微分几何','Differential geometry')")
    project(source, output)
    result = read_problem(output, 'p1', 'c1', 'source text')
    assert result['msc_name'] == '微分几何'
    assert result['msc_name_scope'] == 'branch'


@pytest.mark.parametrize('status', ['not-json', '[]', '{"event_type":"other","note":"upstream status=solved"}',
                                    '{"event_type":"external_source","note":42}'])
def test_unrecognized_external_status_is_not_interpreted(tmp_path, status):
    source, output = tmp_path / 'source.sqlite', tmp_path / 'output.sqlite'
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.execute('INSERT INTO external_card_meta(card_id,upstream_status_json) VALUES (?,?)', ('c1', status))
    project(source, output)
    assert read_card(output, 'c1', 'p1', 'source text')['upstream_status_note'] is None


def test_internal_page_displays_metadata_only_for_matching_source(tmp_path, monkeypatch):
    import importlib
    from fastapi.testclient import TestClient
    from site_app.internal_archive_builder import build

    source, metadata, index = [tmp_path / name for name in ('source.sqlite', 'metadata.sqlite', 'index.sqlite')]
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript('''
          CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict);
          CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);
          INSERT INTO papers(arxiv_id,title,authors_json,journal_name,crossref_doi,pub_year)
            VALUES ('1234.56789','A paper $&amp;#92;mathbb{R}$ <script>','["A. Author"]','A journal','10.1/example',2025);
          UPDATE problems SET arxiv_id='1234.56789',msc_primary='14A05',msc_secondary_json='["53C44"]',paper_time_status='not_a_proposition',flag_for_human='review' WHERE id='c1';
          UPDATE canonical_problem SET msc_secondary='not-json' WHERE canonical_uid='p1';
          INSERT INTO msc_code VALUES ('14A05','Algebraic geometry','代数几何');
          INSERT INTO paper_cite_stats(arxiv_id,n_total,n_2021_2026,latest_citing) VALUES('1234.56789',0,0,2025);
          INSERT INTO objective_feature_snapshots(canonical_uid,n_total_citations,n_recent_citations,created_at) VALUES('p1',12,2,'2026-01-01');
          INSERT INTO solver_attempt(id,canonical_uid,engine,created_at) VALUES(1,'p1','fixture','2026-01-02');
          INSERT INTO progress_verdict(id,attempt_id,level) VALUES(1,1,2);
          INSERT INTO problems(id,canonical_uid,self_contained,msc_primary,difficulty_hint) VALUES('c2',NULL,'External card','14A05','L1');
          INSERT INTO external_card_meta(card_id,source_dataset,source_id,source_url,license,difficulty_prior,
                                         upstream_set,upstream_category,proposed_by,upstream_status_json,created_at)
            VALUES('c2','Example dataset','example-1','https://example.org/problem','CC BY 4.0','L1',
                   'Example set','Number Theory','A. Proposer <script>',
                   '{"event_type":"external_source","note":"upstream status=solved"}','2026-09-29T18:58:03+00:00');
        ''')
    project(source, metadata)
    build(source, index)
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('DEMO_FIXTURES', '0')
    monkeypatch.setenv('COMMUNITY_DB', str(index))
    monkeypatch.setenv('PROBLEM_METADATA_DB', str(metadata))
    monkeypatch.delenv('PROBLEM_EDITORIAL_DB', raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        page = client.get('/problems/p1')
        assert page.status_code == 200
        assert '代数几何' in page.text and 'A. Author' in page.text
        assert r'A paper $\mathbb{R}$ &lt;script&gt;' in page.text
        assert '<script>' not in page.text
        assert 'hard' in page.text and '机器先验' in page.text
        assert '重要性分档' in page.text and '内部数据' in page.text
        assert '关联论文引用数：0' in page.text and '问题特征快照引用数：12' in page.text
        assert '机器求解尝试：1 次' in page.text and '原判定等级 2' in page.text
        filtered = client.get('/internal/problem-index', params={'msc': '14', 'state': 'open'})
        assert filtered.status_code == 200 and 'p1' in filtered.text and '14A05' in filtered.text
        assert '原题卡标记为非独立命题' in filtered.text and '需人工复核' in filtered.text
        assert 'p1' in client.get('/internal/problem-index', params={'msc': '53'}).text
        assert 'p1' in client.get('/internal/problem-index', params={'q': '代数几何'}).text
        assert 'p1' not in client.get('/internal/problem-index', params={'q': '%'}).text
        assert client.get('/internal/problem-index', params={'msc': '14%'}).status_code == 422
        assert client.get('/internal/problem-index', params={'state': 'unknown'}).status_code == 422
        card = client.get('/internal/cards/c2')
        assert card.status_code == 200 and '原库未关联规范问题编号' in card.text
        assert '代数几何' in card.text and 'CC BY 4.0' in card.text and '外部来源原始难度' in card.text
        assert 'Number Theory' in card.text and 'Example set' in card.text
        assert 'A. Proposer &lt;script&gt;' in card.text
        assert 'upstream status=solved' in card.text and '2026-09-29T18:58:03+00:00' in card.text
        assert '来源记录' in card.text and '待核对' in card.text
        assert '<script>' not in card.text
        with sqlite3.connect(index) as db:
            db.execute("UPDATE research_cards SET statement='changed card source' WHERE id='c2'")
        stale_card = client.get('/internal/cards/c2')
        assert '元数据与当前来源不匹配' in stale_card.text
        assert 'A. Proposer' not in stale_card.text
        monkeypatch.setenv('PROBLEM_METADATA_DB', str(tmp_path / 'absent.sqlite'))
        assert '元数据暂不可用' in client.get('/problems/p1').text
        assert client.get('/internal/problem-index').status_code == 503
        monkeypatch.setenv('PROBLEM_METADATA_DB', str(metadata))
        assert client.get('/problems/p1', headers={'Host': 'outside.example'}).status_code == 403
        with sqlite3.connect(index) as db:
            db.execute("UPDATE problems SET statement='changed source' WHERE problem_uid='p1'")
        page = client.get('/problems/p1')
        assert '暂不展示' in page.text and '重要性分档' not in page.text
        assert 'p1' not in client.get('/internal/problem-index', params={'msc': '14'}).text
