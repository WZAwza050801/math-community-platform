import importlib
import hashlib
import sqlite3
from pathlib import Path

import pytest

from site_app.internal_archive_builder import build


def test_problem_math_script_cache_version_matches_all_templates():
    root = Path(__file__).parents[1] / 'site_app'
    version = hashlib.sha256((root / 'static/problem-math.js').read_bytes()).hexdigest()[:12]
    templates = ('problem.html', 'problems.html', 'internal_card.html', 'internal_cards.html',
                 'internal_editorial_detail.html', 'internal_problem_index.html')
    for name in templates:
        assert f'/static/problem-math.js?v={version}' in (root / 'templates' / name).read_text(encoding='utf-8')


def test_internal_index_retains_blocked_unlinked_and_index_evidence(tmp_path, monkeypatch):
    source = tmp_path / 'source.sqlite'
    db = sqlite3.connect(source)
    db.executescript('''
      CREATE TABLE canonical_problem(canonical_uid TEXT, rep_card_id TEXT, review_state TEXT, status TEXT, msc_primary TEXT);
      CREATE TABLE problems(id TEXT, canonical_uid TEXT, self_contained TEXT, label TEXT, paper_time_status TEXT,
        flag_for_human TEXT, arxiv_id TEXT, pub_year INTEGER, msc_primary TEXT, original_quote TEXT);
      CREATE TABLE papers(arxiv_id TEXT, title TEXT);
      CREATE TABLE external_card_meta(card_id TEXT, source_dataset TEXT, source_url TEXT, license TEXT, source_id TEXT);
      CREATE TABLE canonical_statement(canonical_uid TEXT, statement_en TEXT, review_state TEXT, build_mode TEXT);
      CREATE TABLE status_event(id INTEGER, canonical_uid TEXT, event_type TEXT, year INTEGER, source_card_id TEXT,
        source_arxiv_id TEXT, source_url TEXT);
      CREATE TABLE canon_verdicts(a_id TEXT,b_id TEXT,verdict TEXT);
      CREATE TABLE canon_verdicts_2nd(a_id TEXT,b_id TEXT,verdict TEXT);
      INSERT INTO canonical_problem VALUES ('op-1','c1','blocked','solved','11A01');
      INSERT INTO problems VALUES ('c1','op-1','A known statement','solved_in_paper','solved_in_paper','review',
        '2205.09102',2025,'11A01','PRIVATE QUOTE');
      INSERT INTO problems VALUES ('c2',NULL,'Unlinked statement','open_problem','open_at_paper_time','',
        NULL,2025,NULL,'PRIVATE QUOTE');
      INSERT INTO papers VALUES ('2205.09102','A paper');
      INSERT INTO external_card_meta VALUES ('c2','dataset','https://example.org/p/1 (record id=1)','CC BY 4.0','1');
      INSERT INTO canonical_statement VALUES ('op-1','Variant','ungraded','synthesized');
      INSERT INTO status_event VALUES (1,'op-1','solved_in_paper',2025,'c1','2205.09102',NULL);
      INSERT INTO canon_verdicts VALUES ('c2','c1','same');
      INSERT INTO canon_verdicts_2nd VALUES ('c2','c1','distinct');
    ''')
    db.commit(); db.close()
    target = tmp_path / 'site.sqlite'
    counts = build(source, target)
    assert counts['problems'] == 1 and counts['cards'] == 2 and counts['unlinked'] == 1
    assert counts['research_events'] == 1 and counts['research_suggestions'] == 2
    with sqlite3.connect(target) as out:
        assert out.execute('SELECT overall_status FROM problems').fetchone()[0] == 'pending_verification'
        assert out.execute('SELECT review_state,source_status,variant FROM research_meta').fetchone() == ('blocked', 'solved', 'Variant')
        assert out.execute('SELECT canonical_uid,source_url,source_license FROM research_cards WHERE id=?', ('c2',)).fetchone() == (None, 'https://example.org/p/1', 'CC BY 4.0')
        assert out.execute('SELECT group_concat(verdict) FROM research_suggestions').fetchone()[0] == 'same,distinct'
        assert 'PRIVATE QUOTE' not in str(out.execute('SELECT * FROM research_cards').fetchall())
        out.execute('INSERT INTO research_macro_candidates VALUES (?,?,?,?)', ('op-1', '2205.09102', r'\C', r'\mathbb{C}'))
    from site_app.problem_editorial_store import initialize, save_draft, digest
    editorial = tmp_path / 'editorial.sqlite'
    initialize(target, editorial)
    from site_app.problem_editorial_l186 import store_evidence
    store_evidence(editorial, [{'uid': 'op-1', 'arxiv': '2205.09102', 'source_sha256': 'a' * 64,
                                'macros': {'\\Q': '\\mathbb{Q}'}}], {'op-1': '2205.09102'})
    save_draft(editorial, 'op-1', digest('A known statement'), 'Editorial title',
               '<!-- problem-markdown-v1 -->\n## Editorial title\n\nEdited reading version.', 'test')
    with pytest.raises(ValueError):
        build(source, target)
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('DEMO_FIXTURES', '0')
    monkeypatch.setenv('COMMUNITY_DB', str(target))
    monkeypatch.setenv('PROBLEM_EDITORIAL_DB', str(editorial))
    from fastapi.testclient import TestClient
    import site_app.internal_archive as internal_archive
    internal_archive = importlib.reload(internal_archive)
    with TestClient(internal_archive.app) as client:
        listing = client.get('/problems')
        assert listing.status_code == 200 and '内部研究索引' in listing.text
        detail = client.get('/problems/op-1')
        assert detail.status_code == 200 and '受限待复核' in detail.text and '论文中解决' in detail.text
        math_script = Path(__file__).parents[1] / 'site_app' / 'static' / 'problem-math.js'
        assert '/static/problem-math.js?v=' + hashlib.sha256(math_script.read_bytes()).hexdigest()[:12] in detail.text
        assert 'Editorial title' in detail.text and 'Edited reading version.' in detail.text
        assert 'A known statement' in detail.text and '待数学核对' in detail.text
        unpinned = '{"kind":"source_macro_exact_l187"}'
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET provenance=? WHERE uid='op-1'", (unpinned,))
            db.execute("UPDATE editorial_history SET provenance=? WHERE uid='op-1'", (unpinned,))
        assert '相关修订未记录固定版本源码包证据' in client.get('/problems/op-1').text
        incomplete = '{"kind":"source_macro_l186","arxiv":"1612.04424","source_sha256":"561754282523224539c615969de6a50902a90f525eeb785a73ddb8369a9d50c8"}'
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET provenance=? WHERE uid='op-1'", (incomplete,))
            db.execute("UPDATE editorial_history SET provenance=? WHERE uid='op-1'", (incomplete,))
        assert '缺少外部输入的论文缓存' in client.get('/problems/op-1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET provenance='test' WHERE uid='op-1'")
            db.execute("UPDATE editorial_history SET provenance='test' WHERE uid='op-1'")
        save_draft(editorial, 'op-1', digest('A known statement'), 'Needs review',
                   '<!-- problem-markdown-v1 -->\n## Needs review\n\nMachine draft. $\\unknownxyz{x}$', 'machine',
                   expected_revision=1, status='pending_review')
        with sqlite3.connect(editorial) as db:
            db.execute("INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES('op-1',2,1,1,1)")
            db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('op-1',2,?,'fixture','needs_revision','check','{}')", (digest('A known statement'),))
        from scripts.research_body_math_scan_l188 import scan as scan_body
        body_audit = tmp_path / 'body-audit.sqlite'
        scan_body(target, editorial, body_audit)
        monkeypatch.setenv('PROBLEM_BODY_AUDIT_DB', str(body_audit))
        pending_page = client.get('/problems/op-1')
        assert 'Machine draft.' in pending_page.text and '机器整理稿 · 待数学核对' in pending_page.text
        assert '正文中的研究状态反映资料记录时点，最新进展尚待核对' in pending_page.text
        assert '机器核对发现疑点' in pending_page.text and '部分公式需要检查' in pending_page.text
        assert '对照原文并参与审校' in pending_page.text
        assert 'Needs review' in client.get('/internal/editorial').text
        assert client.get('/internal/editorial?view=math').status_code == 200
        assert client.get('/internal/editorial?view=review').status_code == 200
        comparison = client.get('/internal/editorial/op-1')
        assert 'Machine draft.' in comparison.text and 'A known statement' in comparison.text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET status='needs_revision',markdown='' WHERE uid='op-1'")
        fallback = client.get('/problems/op-1')
        assert '暂无与当前原文匹配的可靠阅读稿' in fallback.text and 'A known statement' in fallback.text
        assert '正文中的研究状态反映资料记录时点，最新进展尚待核对' in fallback.text
        save_draft(editorial, 'op-1', digest('A known statement'), 'Manual format',
                   '<!-- problem-markdown-v1 -->\n## Manual format\n\nSource text.',
                   'L188 source-faithful manual formatting; mathematics not reviewed',
                   expected_revision=2, status='pending_review')
        assert '人工排版稿 · 待数学核对' in client.get('/problems/op-1').text
        assert '内部人工排版稿' in client.get('/internal/editorial/op-1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET provenance=? WHERE uid='op-1'", ('L179; source card OP-17E8808448C9; arXiv 2205.09102v4',))
        assert '人工排版稿 · 待数学核对' in client.get('/problems/op-1').text
        assert '内部人工排版稿' in client.get('/internal/editorial/op-1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET provenance=? WHERE uid='op-1'", ('{"kind":"l188_source_faithful_manual"}',))
        assert '人工排版稿 · 待数学核对' in client.get('/problems/op-1').text
        assert '内部人工排版稿' in client.get('/internal/editorial/op-1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET status='needs_revision',provenance=? WHERE uid='op-1'",
                       ('L188 quarantine: model process text in reading draft; raw source retained',))
        assert '混入了模型的生成过程' in client.get('/internal/editorial/op-1').text
        assert '暂无与当前原文匹配的可靠阅读稿' in client.get('/problems/op-1').text
        assert '候选宏定义' in detail.text and r'\mathbb{C}' in detail.text
        assert r'\mathbb{Q}' in detail.text
        card = client.get('/internal/cards/c2')
        assert card.status_code == 200 and '未关联规范问题编号' in card.text
        assert 'same' in card.text and 'distinct' in card.text
        assert client.get('/internal/cards', headers={'Host': 'example.com'}).status_code == 403
        assert client.get('/internal/cards?unlinked=1').status_code == 200
    from site_app.editorial_app import app as portable_app
    with TestClient(portable_app) as client:
        assert 'Machine draft.' not in client.get('/problems/op-1').text
    save_draft(editorial, 'op-1', digest('A known statement'), 'Editorial title',
               '<!-- problem-markdown-v1 -->\n## Editorial title\n\nEdited reading version.', 'test', expected_revision=3)
    with TestClient(portable_app) as client:
        detail = client.get('/problems/op-1')
        assert detail.status_code == 200 and 'Edited reading version.' in detail.text
        assert 'A known statement' in detail.text
