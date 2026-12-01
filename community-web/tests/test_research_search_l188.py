import importlib.util
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from test_research_metadata_l188 import make_snapshot
from site_app.internal_archive_builder import build
from site_app.problem_editorial_store import digest, initialize as initialize_editorial, save_draft
from site_app.research_metadata_l188 import project
from site_app.research_review_l188 import add, initialize as initialize_reviews


def test_source_pictograph_hint_is_visible_and_filterable_without_changing_source(tmp_path, monkeypatch):
    source, metadata, index, editorial = [tmp_path / name for name in
                                         ('source.sqlite', 'metadata.sqlite', 'index.sqlite', 'editorial.sqlite')]
    make_snapshot(source)
    statement = 'A source symbol 🔍varphi; intentional emoji are also possible.'
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict); CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);''')
        db.execute("UPDATE problems SET self_contained=? WHERE id='c1'", (statement,))
    project(source, metadata)
    build(source, index)
    initialize_editorial(index, editorial)
    save_draft(editorial, 'p1', digest(statement), 'Title',
               '<!-- problem-markdown-v1 -->\n## Title\n\n' + statement, 'test', status='pending_review')
    for name, value in {'SITE_ENV': 'test', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
                        'PROBLEM_METADATA_DB': str(metadata), 'PROBLEM_EDITORIAL_DB': str(editorial),
                        'PROBLEM_RESEARCH_ACCESS': 'loopback'}.items():
        monkeypatch.setenv(name, value)
    for name in ('PROBLEM_REVIEW_DB', 'PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB'):
        monkeypatch.delenv(name, raising=False)
    spec = importlib.util.spec_from_file_location('site_app._test_l188_source_symbol',
                                                   Path(__file__).parents[1] / 'site_app' / 'internal_archive.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with TestClient(module.app) as client:
        result = client.get('/internal/problem-index', params={'issue': 'source_symbol'})
        assert result.status_code == 200 and '/problems/p1' in result.text
        assert '原文图形字符待核对' in result.text
        for url in ('/problems/p1', '/internal/editorial/p1'):
            page = client.get(url)
            assert page.status_code == 200 and '原始陈述包含图形字符' in page.text
            assert '可能是正常文字' in page.text and '🔍varphi' in page.text
        with sqlite3.connect(index) as db:
            assert db.execute("SELECT statement FROM problems WHERE problem_uid='p1'").fetchone()[0] == statement
    from site_app.research_search_l188 import search
    assert search(index, metadata, None, issue='source_symbol')['total'] == 1
    assert search(index, metadata, None)['items'][0]['source_symbol_hint'] == 1
    from site_app.research_aux_math_l188 import has_pictographic_source_symbol
    assert not has_pictographic_source_symbol('普通数学 ℝ ∞ α')
    assert has_pictographic_source_symbol('🌀')


def test_audit_filter_uses_current_source_and_revision(tmp_path, monkeypatch):
    source, metadata, index, editorial, reviews = [tmp_path / name for name in
        ('source.sqlite', 'metadata.sqlite', 'index.sqlite', 'editorial.sqlite', 'reviews.sqlite')]
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript('''
          CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict);
          CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);
          INSERT INTO canonical_problem(canonical_uid,rep_card_id,status,msc_primary) VALUES
             ('p2','c2','open','14A05'),('p3','c3','open','14A05');
          INSERT INTO problems(id,canonical_uid,self_contained,msc_primary) VALUES
             ('c2','p2','second source','14A05'),('c3','p3','third source','14A05');
          UPDATE problems SET msc_primary='14A05' WHERE id='c1';
        ''')
    project(source, metadata)
    build(source, index)
    with sqlite3.connect(index) as db:
        db.execute("UPDATE research_meta SET variant=? WHERE uid='p1'", (r'Bad $\unknownxyz{x}$',))
    from scripts.research_aux_math_scan_l188 import analyze, write_audit_db
    variant_audit = tmp_path / 'variant-audit.sqlite'
    write_audit_db(analyze(index), variant_audit)
    initialize_editorial(index, editorial)
    save_draft(editorial, 'p1', digest('source text'), 'First',
               '<!-- problem-markdown-v1 -->\n## First\n\nA draft $\\unknownxyz{x}$. Also x_1 = 2.', 'test', status='pending_review')
    save_draft(editorial, 'p2', digest('second source'), 'Second',
               '<!-- problem-markdown-v1 -->\n## Second\n\nA $\x0crac{1}{2}$ draft.', 'test', status='pending_review')
    initialize_reviews(reviews)
    add(reviews, 'p1', 'teacher', 'a' * 20, 'needs_revision', '核对条件', digest('source text'), 1)
    with sqlite3.connect(editorial) as db:
        db.execute("DELETE FROM editorial WHERE uid='p3'")
        db.execute("INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES('p1',1,2,1,0)")
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p2',1,?,'fixture','needs_revision','check','{}')", (digest('second source'),))
        db.execute('''CREATE TABLE editorial_source_findings(uid TEXT,revision INTEGER,source_hash TEXT,arxiv TEXT,
                      paper_sha256 TEXT,location TEXT,summary TEXT,created_at TEXT)''')
        db.execute('INSERT INTO editorial_source_findings VALUES(?,?,?,?,?,?,?,?)',
                   ('p1', 1, digest('source text'), 'math/9609207', 'f' * 64, 'Chapter 2',
                    '可能不一致 <script>', '2026-11-29T00:00:00Z'))
    from scripts.research_body_math_scan_l188 import scan as scan_body
    body_audit = tmp_path / 'body-audit.sqlite'
    scan_body(index, editorial, body_audit)
    for name, value in {'SITE_ENV': 'test', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(index),
                        'PROBLEM_METADATA_DB': str(metadata), 'PROBLEM_EDITORIAL_DB': str(editorial),
                        'PROBLEM_REVIEW_DB': str(reviews), 'PROBLEM_VARIANT_AUDIT_DB': str(variant_audit),
                        'PROBLEM_BODY_AUDIT_DB': str(body_audit)}.items():
        monkeypatch.setenv(name, value)
    spec = importlib.util.spec_from_file_location('site_app._test_l188_archive',
                                                   Path(__file__).parents[1] / 'site_app' / 'internal_archive.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with TestClient(module.app) as client:
        all_items = client.get('/internal/problem-index', params={'msc': '14'})
        assert all_items.status_code == 200
        assert '本版本已有师生意见' in all_items.text and '本版本暂无师生意见' in all_items.text
        assert '审校版本暂不可用' in all_items.text and '不代表审核通过' in all_items.text
        noted = client.get('/internal/problem-index', params={'msc': '14', 'audit': 'noted'})
        assert '/problems/p1' in noted.text and '/problems/p2' not in noted.text
        pending = client.get('/internal/problem-index', params={'msc': '14', 'audit': 'pending'})
        assert '/problems/p1' not in pending.text and '/problems/p2' in pending.text and '/problems/p3' not in pending.text
        needs = client.get('/internal/problem-index', params={'msc': '14', 'audit': 'needs_revision'})
        assert needs.status_code == 200 and '/problems/p1' in needs.text and '/problems/p2' not in needs.text
        assert '有人提出需要修改' in needs.text
        add(reviews, 'p1', 'student', 'b' * 20, 'consistent', '核对了公式', digest('source text'), 1)
        add(reviews, 'p2', 'teacher', 'c' * 20, 'consistent', '核对了来源', digest('second source'), 1)
        consistent = client.get('/internal/problem-index', params={'msc': '14', 'audit': 'consistent'})
        assert consistent.status_code == 200 and '/problems/p1' in consistent.text and '/problems/p2' in consistent.text
        assert '有人认为与来源一致' in consistent.text and '有人提出需要修改' in consistent.text
        assert '/problems/p2' not in client.get('/internal/problem-index', params={'audit': 'pending'}).text
        assert client.get('/internal/problem-index', params={'audit': 'approved'}).status_code == 422
        math = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'math'})
        assert math.status_code == 200 and '/problems/p1' in math.text and '/problems/p2' not in math.text
        assert '公式需检查' in math.text
        bare = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'bare_math'})
        assert bare.status_code == 200 and '/problems/p1' in bare.text and '/problems/p2' not in bare.text
        assert '疑似未定界公式' in bare.text
        assert '正文可能含未定界的数学表达' in client.get('/problems/p1').text
        hint_unscanned = client.get('/internal/problem-index', params={'issue': 'hints_unscanned'})
        assert hint_unscanned.status_code == 200 and '/problems/p2' in hint_unscanned.text
        with sqlite3.connect(editorial) as db:
            original_p1 = db.execute("SELECT markdown FROM editorial WHERE uid='p1'").fetchone()[0]
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p1'", (original_p1 + ' changed',))
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'issue': 'bare_math'}).text
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'hints_unscanned'}).text
        assert '正文可能含未定界的数学表达' not in client.get('/problems/p1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p1'", (original_p1,))
        flagged = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'machine'})
        assert flagged.status_code == 200 and '/problems/p2' in flagged.text and '/problems/p1' not in flagged.text
        assert '机器核对有疑点' in flagged.text
        unreviewed = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'machine_unreviewed'})
        assert unreviewed.status_code == 200 and '/problems/p1' in unreviewed.text and '/problems/p2' not in unreviewed.text
        assert '当前稿尚无独立机器核对' in unreviewed.text
        with sqlite3.connect(editorial) as db:
            db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'l188-carried:test','needs_revision','old','{}')", (digest('source text'),))
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'machine_unreviewed'}).text
        with sqlite3.connect(editorial) as db:
            db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',1,?,'l188-targeted:deepseek-flash:overline-v1','needs_revision','specific check','{}')", (digest('source text'),))
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'machine_unreviewed'}).text
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'machine'}).text
        assert 'DeepSeek 局部符号检查（仅上划线）' in client.get('/internal/editorial/p1').text
        unscanned = client.get('/internal/problem-index', params={'issue': 'unscanned'})
        assert '/problems/p2' not in unscanned.text and '/problems/p1' not in unscanned.text and '/problems/p3' not in unscanned.text
        with sqlite3.connect(editorial) as db:
            original_p2 = db.execute("SELECT markdown FROM editorial WHERE uid='p2'").fetchone()[0]
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p2'", (original_p2 + ' changed',))
        assert '/problems/p2' in client.get('/internal/problem-index', params={'issue': 'unscanned'}).text
        assert '当前稿尚无与本版渲染器匹配的公式检查记录' in client.get('/problems/p2').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p2'", (original_p2,))
        assert client.get('/internal/problem-index', params={'issue': 'invalid'}).status_code == 422
        source_issue = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'source'})
        assert source_issue.status_code == 200 and '/problems/p1' in source_issue.text and '/problems/p2' not in source_issue.text
        assert '来源对照需复核' in source_issue.text
        control_issue = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'control'})
        assert control_issue.status_code == 200 and '/problems/p2' in control_issue.text and '/problems/p1' not in control_issue.text
        assert '控制字符需核对' in control_issue.text
        assert '控制字符需核对' in client.get('/problems/p2').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p2'",('bad\x7fvalue',))
        assert '/problems/p2' in client.get('/internal/problem-index', params={'issue':'control'}).text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p2'",(original_p2,))
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p2'",('Measure $\nu_A(S)$.',))
        newline_issue = client.get('/internal/problem-index', params={'issue':'control'})
        assert '/problems/p2' in newline_issue.text and '公式换行或控制字符需核对' in newline_issue.text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p2'",(original_p2,))
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET title=? WHERE uid='p1'", ('A\x08ad title',))
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'control'}).text
        assert '控制字符需核对' in client.get('/problems/p1').text
        from site_app.research_search_l188 import search
        with sqlite3.connect(index) as db:
            source_title=db.execute("SELECT title FROM problems WHERE problem_uid='p1'").fetchone()[0]
        assert search(index,metadata,editorial,query='p1')['items'][0]['title']==source_title
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET title=?,provenance=? WHERE uid='p1'",
                       ('Machine $\nu$', '{"kind":"machine_rewrite"}'))
        assert search(index,metadata,editorial,query='p1')['items'][0]['title']==source_title
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET title='First',provenance='test' WHERE uid='p1'")
        variant_issue = client.get('/internal/problem-index', params={'msc': '14', 'issue': 'variant'})
        assert variant_issue.status_code == 200 and '/problems/p1' in variant_issue.text and '/problems/p2' not in variant_issue.text
        assert '原库陈述公式需检查' in variant_issue.text
        with sqlite3.connect(index) as db:
            db.execute("UPDATE research_meta SET variant='changed' WHERE uid='p1'")
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'issue': 'variant'}).text
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'variant_unscanned'}).text
        from site_app import research_aux_math_l188
        with monkeypatch.context() as changed_renderer:
            changed_renderer.setattr(research_aux_math_l188, 'renderer_sha256', lambda: 'changed')
            assert client.get('/internal/problem-index').status_code == 200
            assert client.get('/internal/problem-index', params={'issue': 'variant'}).status_code == 422
        detail = client.get('/problems/p1')
        assert '来源对照需复核' in detail.text and 'Chapter 2' in detail.text and '可能不一致 &lt;script&gt;' in detail.text
        review_detail = client.get('/internal/editorial/p1')
        assert '来源对照需复核' in review_detail.text and 'Chapter 2' in review_detail.text and '可能不一致 &lt;script&gt;' in review_detail.text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET status='needs_revision' WHERE uid='p1'")
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'source'}).text
        assert '来源对照需复核' in client.get('/problems/p1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET status='pending_review' WHERE uid='p1'")
        save_draft(editorial, 'p1', digest('source text'), 'Revised',
                   '<!-- problem-markdown-v1 -->\n## Revised\n\nNew draft.', 'test',
                   expected_revision=1, status='pending_review')
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'audit': 'noted'}).text
        assert '/problems/p1' in client.get('/internal/problem-index', params={'audit': 'pending'}).text
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'audit': 'needs_revision'}).text
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'audit': 'consistent'}).text
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'issue': 'math'}).text
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'unscanned'}).text
        assert '/problems/p1' in client.get('/internal/problem-index', params={'issue': 'source'}).text
        stale_detail = client.get('/problems/p1').text
        assert '来源对照需复核' in stale_detail and '旧稿第 1 版的线索' in stale_detail
        stale_review = client.get('/internal/editorial/p1').text
        assert '来源对照需复核' in stale_review and '旧稿第 1 版的线索' in stale_review
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET draft_source_hash=? WHERE uid='p1'", ('f' * 64,))
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'audit': 'pending'}).text
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'audit': 'needs_revision'}).text
        assert '/problems/p1' not in client.get('/internal/problem-index', params={'audit': 'consistent'}).text
        assert '审校版本暂不可用' in client.get('/internal/problem-index', params={'q': 'p1'}).text
        with sqlite3.connect(editorial) as db:
            db.execute('DROP TABLE editorial_math_audit')
        assert client.get('/internal/problem-index').status_code == 200
        assert client.get('/internal/problem-index', params={'issue': 'math'}).status_code == 200
        with sqlite3.connect(body_audit) as db:
            db.execute("UPDATE scan_manifest SET renderer_sha256='stale'")
        assert client.get('/internal/problem-index', params={'issue': 'math'}).status_code == 422
        assert '正文公式检查记录不可用' in client.get('/internal/problem-index').text
        assert client.get('/internal/problem-index', params={'issue': 'machine'}).status_code == 200
        monkeypatch.setenv('PROBLEM_REVIEW_DB', str(tmp_path / 'missing.sqlite'))
        assert client.get('/internal/problem-index', params={'audit': 'pending'}).status_code == 503
