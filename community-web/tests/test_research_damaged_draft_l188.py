import importlib.util
import html
import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from test_research_metadata_l188 import make_snapshot
from site_app.internal_archive_builder import build
from site_app.problem_editorial_store import digest, initialize, save_draft


def test_damaged_machine_draft_prefers_source_and_preserves_review_access(tmp_path, monkeypatch):
    source, site, editorial = (tmp_path / name for name in ('source.db','site.db','editorial.db'))
    make_snapshot(source)
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
            CREATE TABLE canon_verdicts(a_id,b_id,verdict); CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);''')
    build(source,site)
    initialize(site,editorial)
    bad='<!-- problem-markdown-v1 -->\n## Machine title\n\nIncorrect symbol $\\foo\x08ar{z}$.'
    save_draft(editorial,'p1',digest('source text'),'Machine title',bad,
               json.dumps({'kind':'machine_rewrite'}),status='pending_review')
    for key,value in {'SITE_ENV':'test','DEMO_FIXTURES':'0','COMMUNITY_DB':str(site),
                      'PROBLEM_EDITORIAL_DB':str(editorial),'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():
        monkeypatch.setenv(key,value)
    for key in ('PROBLEM_BODY_AUDIT_DB','PROBLEM_METADATA_DB','PROBLEM_REVIEW_DB'):
        monkeypatch.delenv(key,raising=False)
    spec=importlib.util.spec_from_file_location('site_app._test_l188_damaged',Path(__file__).parents[1]/'site_app/internal_archive.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with TestClient(module.app) as client:
        page=client.get('/problems/p1')
        assert page.status_code==200
        assert '机器稿含不可见控制字符' in page.text and '先显示原始陈述' in page.text
        assert page.text.count('控制字符')==1 and '标题为机器生成' in page.text
        assert 'data-problem-statement-source>source text</div>' in page.text
        assert '查看受损机器稿源码' in page.text and 'Incorrect symbol' in page.text
        assert '对照原文并参与审校' in page.text
        with sqlite3.connect(editorial) as db:
            assert db.execute("SELECT markdown FROM editorial WHERE uid='p1'").fetchone()[0]==bad
        # Tabs and CR can be legitimate whitespace, so they are not enough to switch the primary text.
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=? WHERE uid='p1'",('Machine text\twith tab\rand return.',))
        page=client.get('/problems/p1')
        assert '先显示原始陈述' not in page.text and 'Machine text' in page.text
        # JSON escape damage can turn the start of a TeX command into a tab,
        # including cases where the renderer reports no error at all.
        for kind in ('machine_rewrite','json_escape_recovery','inline_double_escape_l187','json_math_opener_l187'):
            tabbed='<!-- problem-markdown-v1 -->\n## Machine title\n\nMap $A \to B$.'
            with sqlite3.connect(editorial) as db:
                db.execute('UPDATE editorial SET markdown=?,provenance=? WHERE uid=?',
                           (tabbed,json.dumps({'kind':kind}),'p1'))
            page=client.get('/problems/p1')
            assert '疑似公式转义受损' in page.text and '先显示原始陈述' in page.text
            assert 'data-problem-statement-source>source text</div>' in page.text
            assert '查看受损机器稿源码' in page.text and '对照原文并参与审校' in page.text
        newline_damaged='<!-- problem-markdown-v1 -->\n## Machine title\n\nThe measure $\nu_A(S)$.'
        with sqlite3.connect(editorial) as db:
            db.execute('UPDATE editorial SET markdown=?,provenance=? WHERE uid=?',
                       (newline_damaged,json.dumps({'kind':'json_escape_recovery'}),'p1'))
        page=client.get('/problems/p1')
        assert '疑似公式换行损坏' in page.text and '先显示原始陈述' in page.text
        assert 'data-problem-statement-source>source text</div>' in page.text
        assert html.escape(newline_damaged) in page.text and '查看受损机器稿源码' in page.text
        with sqlite3.connect(editorial) as db:
            db.execute('UPDATE editorial SET markdown=?,provenance=? WHERE uid=?',
                       ('Machine text\twith tab\rand return.',json.dumps({'kind':'machine_rewrite'}),'p1'))
        # Manual and unknown-origin drafts are not silently switched.
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET markdown=?,provenance=? WHERE uid='p1'",(bad,json.dumps({'kind':'l188_source_faithful_manual'})))
        page=client.get('/problems/p1')
        assert '先显示原始陈述' not in page.text and 'Incorrect symbol' in page.text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET title=? WHERE uid='p1'",('Manual\to',))
        page=client.get('/problems/p1')
        assert '<h1 data-problem-math>Manual\to</h1>' in page.text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET title=?,provenance=? WHERE uid='p1'",('Machine title',json.dumps({'kind':'unknown'})))
        assert '先显示原始陈述' not in client.get('/problems/p1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET status='reviewed',provenance=? WHERE uid='p1'",(json.dumps({'kind':'machine_rewrite'}),))
        assert '先显示原始陈述' not in client.get('/problems/p1').text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET status='pending_review',title=? WHERE uid='p1'",('damaged\x08title',))
        page=client.get('/problems/p1')
        assert '先显示原始陈述' in page.text and '<h1 data-problem-math>damaged' not in page.text
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET title=?,markdown=?,provenance=? WHERE uid='p1'",
                       ('Machine topic','<!-- problem-markdown-v1 -->\n## Machine topic\n\nsource text',
                        json.dumps({'kind':'l188_source_exact_partial_math_v1','title_origin':'machine'})))
        page=client.get('/problems/p1')
        assert '源文逐字整理 · 部分公式排版 · 待数学核对 · 标题为机器生成' in page.text
        assert '先显示原始陈述' not in page.text
        with sqlite3.connect(editorial) as db:
            db.execute('UPDATE editorial SET provenance=? WHERE uid=?',
                       (json.dumps({'kind':'l188_source_exact_partial_paragraphs_v1','title_origin':'machine'}),'p1'))
        page=client.get('/problems/p1')
        assert '源文逐字整理 · 部分公式排版 · 自动分段 · 待数学核对 · 标题为机器生成' in page.text
        for kind,expected in (('l188_source_exact_unformatted_v1','源文整理 · 公式排版待完善 · 待数学核对 · 标题为机器生成'),
                              ('l188_source_exact_unformatted_paragraphs_v1','源文整理 · 公式排版待完善 · 自动分段 · 待数学核对 · 标题为机器生成')):
            with sqlite3.connect(editorial) as db:
                db.execute('UPDATE editorial SET provenance=? WHERE uid=?',(json.dumps({'kind':kind,'title_origin':'machine'}),'p1'))
            assert expected in client.get('/problems/p1').text
        # A source that is itself damaged is still shown, with a separate warning.
        damaged_source='source \x08text'
        with sqlite3.connect(site) as db:
            db.execute("UPDATE problems SET statement=? WHERE problem_uid='p1'",(damaged_source,))
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?,provenance=? WHERE uid='p1'",
                       (digest(damaged_source),digest(damaged_source),bad,json.dumps({'kind':'machine_rewrite'})))
        assert '原始陈述也含控制字符' in client.get('/problems/p1').text


def test_severe_control_detection_excludes_normal_whitespace():
    from site_app.research_aux_math_l188 import has_damaging_control, has_suspicious_control, has_suspected_tex_tab
    assert not has_damaging_control('normal\tline\r\n')
    assert not has_suspected_tex_tab('normal\tline\r\n')
    assert not has_suspected_tex_tab('\textbook')
    for suffix in ('ext{phi}','extbf{R}','o B','imes F','heta','au','ilde{x}'):
        assert has_suspected_tex_tab('\t'+suffix)
    for control in ('\x00','\x08','\x0b','\x0c','\x1f','\x7f'):
        assert has_damaging_control('bad'+control+'value')
        assert has_suspicious_control('bad'+control+'value')


def test_newline_escape_hint_excludes_code_and_nonmatching_lines():
    from site_app.research_aux_math_l188 import has_suspected_tex_newline
    assert has_suspected_tex_newline('The measure $\nu_A(S)$ is defined.')
    assert has_suspected_tex_newline('Connection $L=(F, \nabla(∂)(m_1))$ is defined.')
    assert not has_suspected_tex_newline('The measure $\\nu_A(S)$ is defined.')
    assert not has_suspected_tex_newline('Normal text\nunder a heading.')
    assert not has_suspected_tex_newline('Code `$\nu_A(S)$`.')
    assert not has_suspected_tex_newline('Display $$x +\nu$$.')
