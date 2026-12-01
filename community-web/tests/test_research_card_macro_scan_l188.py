import sqlite3

import pytest

from scripts.research_card_math_scan_l188 import scan
from scripts.research_card_macro_scan_l188 import analyze
from site_app.research_card_editorial_l188 import initialize


def test_source_backed_candidates_and_mismatch_are_read_only(tmp_path):
    site, editorial, audit = [tmp_path / x for x in ('site.sqlite', 'editorial.sqlite', 'audit.sqlite')]
    cache = tmp_path / 'cache'
    cache.mkdir()
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,source_url TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,?,?)', [
            ('a', None, r'Consider $\CC^n$.', 'https://arxiv.org/abs/1234.56789'),
            ('b', None, r'Consider $\CC^n$.', 'https://arxiv.org/abs/1234.56789'),
            ('c', None, r'Consider $\CC^n$.', 'https://arxiv.org/abs/1234.56789'),
            ('d', None, r'Consider $\CC^n$.', 'https://arxiv.org/abs/9999.99999'),
            ('e', None, r'Consider $\CC^n$.', 'https://arxiv.org/abs/1234.56789v2'),
        ])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT PRIMARY KEY)')
        db.execute('CREATE TABLE editorial_history(uid TEXT,revision INTEGER)')
    initialize(editorial)
    paper = cache / '1234.56789.tex'
    paper.write_text(r'\documentclass{article}' '\n' r'\usepackage{amsfonts}' '\n'
                     r'\newcommand{\CC}{\mathbb{C}}' '\n' r'\begin{document}' '\n'
                     r'Example $\CC^n$.' '\n' r'\end{document}', encoding='utf-8')
    scan(site, audit)
    with sqlite3.connect(site) as db:
        db.execute("UPDATE research_cards SET statement='changed' WHERE id='b'")
    with sqlite3.connect(editorial) as db:
        db.execute("INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance) "
                   "VALUES('c',1,'hash','source','Title','draft','manual','test')")
    result = analyze(site, editorial, audit, cache)
    assert result['examined'] == 5
    assert [item['card_id'] for item in result['candidates']] == ['a']
    assert result['skipped']['source_mismatch'] == 1
    assert result['skipped']['existing_draft'] == 1
    assert result['skipped']['paper_unavailable_or_too_large'] == 1
    assert result['skipped']['paper_version_unverified'] == 1
    candidate = result['candidates'][0]
    assert candidate['definitions'] == {r'\CC': r'{\mathbb{C}}'}
    assert candidate['before_fallbacks'] == 1 and candidate['after_fallbacks'] == 0
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT count(*) FROM card_editorial_history').fetchone()[0] == 1
    with sqlite3.connect(audit) as db:
        db.execute("UPDATE scan_manifest SET renderer_sha256='wrong'")
    with pytest.raises(ValueError, match='renderer'):
        analyze(site, editorial, audit, cache)


def test_successful_formula_with_unexpanded_source_macro_is_not_accepted(tmp_path):
    site, editorial, audit = [tmp_path / x for x in ('site.sqlite', 'editorial.sqlite', 'audit.sqlite')]
    cache = tmp_path / 'cache'; cache.mkdir()
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,source_url TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,?,?)',
                   ('a', None, r'$\P^n$ and $\CC^n$', 'https://arxiv.org/abs/1234.56789'))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT PRIMARY KEY)')
        db.execute('CREATE TABLE editorial_history(uid TEXT,revision INTEGER)')
    initialize(editorial)
    (cache/'1234.56789.tex').write_text(r'\documentclass{article}' '\n' r'\usepackage{amsfonts}' '\n'
        r'\def\P{\mathbb{P}}' '\n' r'\def\CC{\mathbb{C}}' '\n' r'\begin{document}x\end{document}', encoding='utf-8')
    scan(site, audit)
    result = analyze(site, editorial, audit, cache)
    assert not result['candidates']
    assert result['skipped']['unexpanded_source_macro'] == 1
