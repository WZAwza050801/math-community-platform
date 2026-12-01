import pytest
import sqlite3

from scripts.research_card_macro_apply_l188 import format_source, source_title


def test_source_defined_macros_expand_only_inside_math():
    source = r"Wilkie's conjecture (paper). Let $\R$ and $\Q$ be fields."
    result, used = format_source(source,{r'\R':r'{\mathbb{R}}',r'\Q':r'{\mathbb{Q}}'})
    assert result == r"Wilkie's conjecture (paper). Let ${\mathbb{R}}$ and ${\mathbb{Q}}$ be fields."
    assert used == {r'\R':r'{\mathbb{R}}',r'\Q':r'{\mathbb{Q}}'}
    assert source_title(source) == "Wilkie's conjecture"


def test_rejects_unknown_context_and_text_mode_macro():
    with pytest.raises(ValueError):
        format_source(r'A reference \R and formula $\Q$.',{r'\R':'R',r'\Q':'Q'})
    with pytest.raises(ValueError):
        format_source(r'Formula $\text{\R}$ and $\Q$.',{r'\R':'R',r'\Q':'Q'})
    with pytest.raises(ValueError):
        source_title(r'First $x$ and then (paper)')
    with pytest.raises(ValueError):
        format_source(r'Formula $\R$ and $unclosed',{r'\R':'R'})


def inputs(tmp_path):
    from test_research_metadata_l188 import make_snapshot
    from site_app.internal_archive_builder import build
    from site_app.research_metadata_l188 import project
    from site_app.problem_editorial_store import initialize as initialize_editorial
    from site_app.research_card_editorial_l188 import initialize
    from site_app.research_review_l188 import initialize as initialize_reviews
    from site_app.research_card_review_l188 import initialize_cards
    from scripts.research_card_draft_scan_l188 import scan
    names=('source.sqlite','site.sqlite','editorial.sqlite','audit.sqlite','metadata.sqlite','reviews.sqlite')
    source,site,editorial,audit,metadata,reviews=[tmp_path/n for n in names]
    make_snapshot(source)
    original = r"Complex-space conjecture (paper). Let $\CC$ and $\R$ be fields."
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict); CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);''')
        db.execute('INSERT INTO problems(id,canonical_uid,self_contained,label,paper_time_status) VALUES(?,NULL,?,?,?)',
                   ('card-a',original,'real_open','open_at_paper_time'))
        db.execute('INSERT INTO external_card_meta(card_id,source_dataset,source_id,source_url,license) VALUES(?,?,?,?,?)',
                   ('card-a','research','source-a','https://arxiv.org/abs/1234.56789','internal'))
    build(source,site);project(source,metadata);initialize_editorial(site,editorial)
    initialize(editorial);initialize_reviews(reviews);initialize_cards(reviews);scan(site,editorial,audit)
    cache=tmp_path/'cache';cache.mkdir()
    (cache/'1234.56789.tex').write_text(r'\documentclass{article}\usepackage{amsfonts}'
        r'\def\CC{\mathbb{C}}\def\R{\mathbb{R}}\begin{document}x\end{document}',encoding='utf8')
    return site,editorial,audit,reviews,cache,metadata,original


def test_batch_replay_source_version_and_paper_evidence(tmp_path,monkeypatch):
    from scripts.research_card_macro_apply_l188 import prepare,apply,_report
    from site_app.research_backup_l188 import verify
    site,editorial,audit,reviews,cache,metadata,original=inputs(tmp_path)
    result=prepare(site,editorial,audit,reviews,cache)
    assert len(result['items'])==1 and result['items'][0]['title']=='Complex-space conjecture'
    assert set(result['items'][0]['definitions'])=={r'\CC',r'\R'}
    report=_report(result)
    assert apply(report,site,editorial,audit,reviews,metadata,cache,tmp_path/'before')=={
        'inserted':1,'already_applied':0}
    verify(tmp_path/'before')
    with sqlite3.connect(editorial) as db:
        saved,markdown=db.execute('SELECT source_text,markdown FROM card_editorial_history').fetchone()
    assert saved==original and r'\mathbb{C}' in markdown and r'\mathbb{R}' in markdown
    from fastapi.testclient import TestClient
    import importlib.util
    from pathlib import Path
    for key,value in {'SITE_ENV':'test','DEMO_FIXTURES':'0','COMMUNITY_DB':str(site),
                      'PROBLEM_EDITORIAL_DB':str(editorial),'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():
        monkeypatch.setenv(key,value)
    for key in ('PROBLEM_METADATA_DB','PROBLEM_REVIEW_DB','PROBLEM_CARD_AUDIT_DB'):
        monkeypatch.delenv(key,raising=False)
    spec=importlib.util.spec_from_file_location('site_app._test_l188_card_macro',Path(__file__).parents[1]/'site_app/internal_archive.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with TestClient(module.app) as client:
        page=client.get('/internal/cards/card-a')
        assert page.status_code==200 and '论文宏定义' in page.text
        assert 'https://arxiv.org/abs/1234.56789' in page.text and '版本待核对' in page.text
    assert apply(report,site,editorial,audit,reviews,metadata,cache,tmp_path/'replay')=={
        'inserted':0,'already_applied':1}
    (cache/'1234.56789.tex').write_text('changed',encoding='utf8')
    with pytest.raises(ValueError,match='Preview changed'):
        apply(report,site,editorial,audit,reviews,metadata,cache,tmp_path/'changed')


def test_batch_respects_human_reviews(tmp_path):
    from scripts.research_card_macro_apply_l188 import prepare,apply,_report
    from site_app.research_card_review_l188 import add_card
    from site_app.problem_editorial_store import digest
    site,editorial,audit,reviews,cache,metadata,original=inputs(tmp_path)
    report=_report(prepare(site,editorial,audit,reviews,cache))
    add_card(reviews,'card-a','teacher','i'*20,'comment','Please check',digest(original))
    with pytest.raises(ValueError,match='Preview changed'):
        apply(report,site,editorial,audit,reviews,metadata,cache,tmp_path/'denied')
    assert not (tmp_path/'denied').exists()


def test_paper_source_link_accepts_only_arxiv_identifiers():
    from site_app.research_card_editorial_l188 import paper_macro_url
    import json
    assert paper_macro_url(json.dumps({'kind':'l188_card_source_macro_v1','arxiv':'math/0105078'})) == 'https://arxiv.org/abs/math/0105078'
    assert paper_macro_url(json.dumps({'kind':'l188_card_source_macro_v1','arxiv':'https://evil.test'})) is None
