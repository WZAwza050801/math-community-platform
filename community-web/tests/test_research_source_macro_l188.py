import pytest

from site_app.research_source_macro_l188 import extract_definitions


def test_repeated_unoptioned_graphicx_does_not_hide_previous_definitions():
    source = paper(r'\usepackage{graphicx,color} \newcommand{\sF}{\mathscr{F}} \usepackage{graphicx}')
    assert extract_definitions(source)[r'\sF'] == r'{\mathscr{F}}'


def test_repeated_package_exception_requires_an_unambiguous_load():
    for preamble in (
        r'\newcommand{\sF}{\mathscr{F}} \usepackage{graphicx}',
        r'\usepackage[demo]{graphicx} \newcommand{\sF}{\mathscr{F}} \usepackage{graphicx}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \usepackage[demo]{graphicx}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \usepackage{later}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \PassOptionsToPackage{demo}{graphicx} \usepackage{graphicx}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \makeatletter \usepackage{graphicx}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \let\usepackage\other \usepackage{graphicx}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \def\usepackage#1{other} \usepackage{graphicx}',
        r'\usepackage{graphicx} \newcommand{\sF}{\mathscr{F}} \newcommand{\load}{\usepackage{graphicx}} \usepackage{graphicx}',
    ):
        assert r'\sF' not in extract_definitions(paper(preamble))


def test_renewcommand_alias_is_counted_but_never_treated_as_new_definition():
    prefix = r'\newcommand{\nc}{\newcommand} \newcommand{\rc}{\renewcommand}'
    definitions = extract_definitions(paper(prefix + r' \nc{\cE}{{\mathcal E}} \rc{\other}{x}'))
    assert definitions[r'\cE'] == r'{\mathcal{E}}'
    assert r'\other' not in definitions
    assert r'\cE' not in extract_definitions(paper(prefix + r' \nc{\cE}{{\mathcal E}} \rc{\cE}{{\mathfrak E}}'))
    assert r'\cE' not in extract_definitions(paper(prefix + r' \nc{\cE}{{\mathcal E}} \rc{\nc}{\def}'))
    assert extract_definitions(paper(prefix + r' \let\other\rc \other{\cE}{\mathfrak E} \nc{\cE}{{\mathcal E}}')) == {}
    assert extract_definitions(paper(prefix + r' \let\renewcommand\other \nc{\cE}{{\mathcal E}}')) == {}
    assert extract_definitions(paper(prefix + r' \def\newcommand#1{bad} \nc{\cE}{{\mathcal E}}')) == {}
    assert extract_definitions(paper(r'\newcommand{\rc}{\renewcommand\def}')) == {}


def test_unary_alias_preserves_following_math_argument():
    from site_app.problem_editorial_l187 import expand_recorded_macros
    from site_app.problem_editorial_latex import render_many
    source = paper(r'\newcommand{\ul}{\underline} \def\mc{\mathcal} \newcommand{\ol}{\overline}')
    definitions = extract_definitions(source)
    assert definitions[r'\ul'] == r'\underline'
    assert definitions[r'\mc'] == r'\mathcal'
    assert definitions[r'\ol'] == r'\overline'
    original = r'Formula $\ul{x}+\mc{F}+\ol{y}$.'
    result = expand_recorded_macros(original, [r'$\ul{x}+\mc{F}+\ol{y}$'], definitions)
    assert result == r'Formula $\underline{x}+\mathcal{F}+\overline{y}$.'
    assert render_many([('x', 0, result)])['x']['fallbacks'] == 0
    assert r'\ul' not in extract_definitions(paper(r'\def\ul{\underline}', r'\def\underline#1{bad}'))
    assert r'\ul' not in extract_definitions(paper(r'\def\ul{\underline}', r'\def\ul{other}'))
    assert r'\ul' not in extract_definitions(paper(r'\newcommand{\ul}[1]{\underline}'))
    assert r'\ul' not in extract_definitions(paper(r'\def\ul{\unknown}'))
    assert r'\bad' not in extract_definitions(paper(r'\def\ul{\underline} \def\bad{\ul^2}'))


def test_grouped_plain_and_text_styles_remain_source_exact():
    definitions = extract_definitions(paper(r'\newcommand{\std}{{std}} \newcommand{\Kl}{\textup{Kl}} \newcommand{\A}{\textnormal{A}}'))
    assert definitions[r'\std'] == r'{{std}}'
    assert definitions[r'\Kl'] == r'{\textup{Kl}}'
    assert definitions[r'\A'] == r'{\textnormal{A}}'
    assert r'\Kl' not in extract_definitions(paper(r'\newcommand{\Kl}{\textup{Kl}}', r'\def\textup#1{bad}'))
    assert r'\std' not in extract_definitions(paper(r'\newcommand{\std}{{\unknown}}'))
    assert r'\Kl' not in extract_definitions(paper(r'\newcommand{\Kl}{\textup{K\input{file}}}'))


def test_static_accent_and_font_superscript_from_paper():
    source = paper(r'\def\tw{\tilde w} \def\hv{\hat{v}} \newcommand{\stackX}{\mathbb{P}^\mathbf{w}}')
    definitions = extract_definitions(source)
    assert definitions[r'\tw'] == r'{\tilde w}'
    assert definitions[r'\hv'] == r'{\hat{v}}'
    assert definitions[r'\stackX'] == r'{\mathbb{P}^\mathbf{w}}'
    assert r'\tw' not in extract_definitions(paper(r'\def\tw{\tilde w}', r'\def\tilde#1{bad}'))
    assert r'\stackX' not in extract_definitions(paper(r'\newcommand{\stackX}{\mathbb{P}^\mathbf{w}}', r'\def\mathbf#1{bad}'))
    assert r'\stackX' not in extract_definitions(paper(r'\newcommand{\stackX}{\mathbb{P}^\mystery{w}}'))


def paper(preamble, body=''):
    return '\\documentclass{article}\n' + preamble + '\n\\begin{document}\n' + body + '\n\\end{document}'


def test_extracts_only_explicit_unique_sphere_redefinition():
    assert extract_definitions(paper(r'\renewcommand{\S}{\mathbb{S}}'))[r'\S'] == r'{\mathbb{S}}'
    assert r'\S' not in extract_definitions(paper(r'\renewcommand{\S}{\mathcal{S}}'))
    assert r'\S' not in extract_definitions(paper(r'\renewcommand{\S}{\mathbb{S}}', r'\def\S{other}'))
    assert r'\S' not in extract_definitions(paper(r'\renewcommand{\S}[1]{\mathbb{#1}}'))
    assert extract_definitions(paper(r'\ifdefined\foo \renewcommand{\S}{\mathbb{S}} \fi')) == {}


def test_extracts_unique_source_definitions_and_safe_aliases():
    source = paper(r'''
        \newcommand{\nc}{\newcommand}
        \newcommand{\C}{{\mathbb C}} \newcommand{\Z}{{\mathbb Z}}
        \nc{\ga}{\mathfrak{a}}
        \nc{\gc}{\mathfrak{c}}
        \nc{\gcp}{{\bar\gc}^\perp}
        \nc{\dgt}{\mathfrak{t}^*}
        \DeclareMathOperator{\Aut}{Aut}
    ''')
    definitions = extract_definitions(source)
    assert definitions['\\C'] == '{\\mathbb{C}}'
    assert definitions['\\Z'] == '{\\mathbb{Z}}'
    assert definitions['\\ga'] == '{\\mathfrak{a}}'
    assert definitions['\\dgt'] == '{\\mathfrak{t}^*}'
    assert definitions['\\gcp'] == '{{\\bar{\\mathfrak{c}}}^\\perp}'
    assert definitions['\\Aut'] == '{\\operatorname{Aut}}'


def test_resolves_unique_nested_math_operator_declaration_alias():
    source = paper(r'''
        \newcommand{\nc}{\newcommand}
        \nc{\dmo}{\DeclareMathOperator}
        \dmo{\Mod}{Mod}
        \dmo{\MCG}{Mod^\pm}
    ''')
    definitions = extract_definitions(source)
    assert definitions[r'\Mod'] == r'{\operatorname{Mod}}'
    assert r'\MCG' not in definitions


def test_known_incomplete_cache_is_never_used_as_complete_paper(monkeypatch):
    import hashlib
    from site_app import research_source_macro_l188 as source_worker
    source = paper(r'\newcommand{\A}{\mathbb{A}}')
    fingerprint = hashlib.sha256('\n'.join(source_worker._without_comments(source).splitlines()).encode('utf8')).hexdigest()
    monkeypatch.setattr(source_worker, 'KNOWN_INCOMPLETE_SOURCE_HASHES', {fingerprint})
    assert source_worker.extract_definitions(source) == {}


@pytest.mark.parametrize('preamble,body', [
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\def\Mod{Other}'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\let\dmo\bad'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\def\DeclareMathOperator#1#2{bad}'),
    (r'\newcommand{\nc}{\newcommand} \dmo{\Mod}{Mod} \nc{\dmo}{\DeclareMathOperator}', ''),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo*{\Mod}{Mod}', ''),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\operatorname} \dmo{\Mod}{Mod}', ''),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\nc{\DeclareMathOperator}{\bad}'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\let\alias\dmo'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\nc{\alias}{\dmo} \alias{\Mod}{Bad}'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\newcommand{\alias}[2]{\dmo{#1}{#2}} \alias{\Mod}{Bad}'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod}', r'\newcommand{\alias}[2]{\DeclareMathOperator{#1}{#2}} \alias{\Mod}{Bad}'),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} {\dmo{\Mod}{Mod}}', ''),
    (r'\newcommand{\nc}{\newcommand} \nc{\dmo}{\DeclareMathOperator} \dmo{\Mod}{Mod} \dmo{\Mod}{Mod}', ''),
])
def test_operator_alias_refuses_redefinition_order_or_ambiguous_forms(preamble, body):
    assert r'\Mod' not in extract_definitions(paper(preamble, body))


def test_skips_redefinitions_parameters_unsupported_and_comment_only_definitions():
    source = paper(r'''
        \newcommand{\nc}{\newcommand}
        \nc{\A}{\mathfrak{A}}
        \newcommand{\bad}[1]{\mathbb{#1}}
        \newcommand{\danger}{\href{https://example.org}{x}}
        % \newcommand{\commented}{\mathbb{C}}
        \newcommand{\Z}{\mathbb{Z}}
        \newcommand{\gc}{\mathfrak{c}}
        \newcommand{\gcp}{{\bar\gc}^\perp}
    ''', r'\renewcommand{\A}{\mathcal{A}} \let\Z=\mathbb \renewcommand{\gc}{\mathcal{C}}')
    definitions = extract_definitions(source)
    assert all(name not in definitions for name in ('\\A', '\\bad', '\\danger', '\\commented', '\\Z', '\\gc', '\\gcp'))


def test_rejects_conditionals_and_ambiguous_alias_definition():
    assert extract_definitions(paper(r'\ifdefined\foo \newcommand{\A}{\mathbb{A}} \fi')) == {}
    source = paper(r'\newcommand{\nc}{\newcommand} \nc{\A}{\mathbb{A}}', r'\def\nc#1#2{#2}')
    assert '\\A' not in extract_definitions(source)
    assert extract_definitions(paper(r'\newcommand{\A}{\mathbb{A}}', r'\input{other}')) == {}
    assert '\\A' not in extract_definitions(paper(r'\newcommand{\A}{\mathbb{A}}', r'\gdef\A{other}'))
    assert '\\A' not in extract_definitions(paper(r'\providecommand{\A}{\mathbb{A}}'))
    assert '\\A' not in extract_definitions(paper(r'\newcommand{\wrapper}{\def\A{\mathbb{A}}}'))
    assert '\\A' not in extract_definitions(paper(r'\newcommand{\A}{\mathbb{A}} \usepackage{later}'))
    assert '\\A' not in extract_definitions(paper(r'\newcommand{\nc}{\newcommand} \usepackage{later} \nc{\A}{\mathbb{A}}'))
    assert '\\A' not in extract_definitions(paper(r'\newcommand{\nc}{\newcommand} \usepackage{later} \nc{\A}{\mathbb{A}} \newcommand{\A}{\mathfrak{A}}'))
    assert extract_definitions(paper(r'\let\nc\newcommand \nc{\A}{\mathbb{A}}')) == {}
    assert extract_definitions(paper(r'\renewcommand{\mathbb}[1]{\mathcal{#1}} \newcommand{\A}{\mathbb{A}}')) == {}


def test_resolves_unique_font_alias_and_preserves_legacy_font_syntax():
    source = paper(r'''
        \newcommand{\mf}{\mathfrak}
        \newcommand{\g}{\mf{g}}
        \def\cV{{\cal V}}
        \def\PP{{\textbf P}}
    ''')
    definitions = extract_definitions(source)
    assert definitions['\\g'] == '{\\mathfrak{g}}'
    assert definitions['\\cV'] == '{{\\cal V}}'
    assert definitions['\\PP'] == '{{\\textbf P}}'
    assert definitions['\\mf'] == '\\mathfrak'


def test_font_alias_is_rejected_if_redefined_or_nested():
    assert '\\g' not in extract_definitions(paper(r'\newcommand{\mf}{\mathfrak} \newcommand{\g}{\mf{g}}', r'\def\mf{other}'))
    assert '\\g' not in extract_definitions(paper(r'{\newcommand{\mf}{\mathfrak}} \newcommand{\g}{\mf{g}}'))
    assert '\\g' not in extract_definitions(paper(r'\newcommand{\mf}[1]{\mathfrak{#1}} \newcommand{\g}{\mf{g}}'))
    assert '\\cV' not in extract_definitions(paper(r'\def\cV{\cal V}'))
    assert extract_definitions(paper(r'\def\cal#1{wrong} \def\cV{{\cal V}}')) == {}


def test_extracts_exact_static_symbols_and_grouped_math_styles():
    source = paper(r'''
        \def\ep{\epsilon}
        \def\mm{\overline{\mathcal{M}}}
        \def\Aut{{\rm Aut}}
        \def\sF{\mathscr{F}}
        \def\rot{\mathop{\mathrm{rot}}}
        \def\vx{\vec{x}}
    ''')
    definitions = extract_definitions(source)
    assert definitions['\\ep'] == '{\\epsilon}'
    assert definitions['\\mm'] == '{\\overline{\\mathcal{M}}}'
    assert definitions['\\Aut'] == '{{\\rm Aut}}'
    assert definitions['\\sF'] == '{\\mathscr{F}}'
    assert definitions['\\rot'] == '{\\mathop{\\mathrm{rot}}}'
    assert definitions['\\vx'] == '{\\vec{x}}'


def test_static_symbols_reject_redefinitions_and_unknown_dependencies():
    assert '\\ep' not in extract_definitions(paper(r'\def\ep{\epsilon}', r'\renewcommand{\epsilon}{\beta}'))
    assert '\\mm' not in extract_definitions(paper(r'\def\mm{\overline{\QQ}}'))
    assert '\\bad' not in extract_definitions(paper(r'\def\bad{\epsilon + \pi}'))
    assert '\\bad' not in extract_definitions(paper(r'\def\bad{\vec{\unknown}}'))
    assert '\\bad' not in extract_definitions(paper(r'\def\bad{\href{https://example.org}{x}}'))
    assert '\\Aut' not in extract_definitions(paper(r'\def\Aut{\rm Aut}'))
    assert extract_definitions(paper(r'\def\rm#1{wrong} \def\Aut{{\rm Aut}}')) == {}


def test_resolves_source_defined_acyclic_macro_dependencies():
    source = paper(r'''
        \def\QQ{\mathbb{Q}}
        \def\Z{\mathbb{Z}}
        \def\ep{\epsilon}
        \def\barQ{\overline{\QQ}}
        \def\Zp{\Z_p}
        \def\ehat{\hat{\ep}}
        \def\copy{\barQ}
    ''')
    definitions = extract_definitions(source)
    assert definitions['\\barQ'] == '{\\overline{{\\mathbb{Q}}}}'
    assert definitions['\\Zp'] == '{{\\mathbb{Z}}_p}'
    assert definitions['\\ehat'] == '{\\hat{{\\epsilon}}}'
    assert definitions['\\copy'] == '{{\\overline{{\\mathbb{Q}}}}}'


def test_macro_dependencies_refuse_cycles_redefinitions_and_non_atomic_body():
    assert '\\A' not in extract_definitions(paper(r'\def\A{\B} \def\B{\A}'))
    assert '\\barQ' not in extract_definitions(paper(r'\def\QQ{\mathbb{Q}} \def\barQ{\overline{\QQ}}', r'\def\QQ{bad}'))
    assert '\\barQ' not in extract_definitions(paper(r'\def\QQ{\mathbb{Q}} \def\barQ{\overline{\QQ}}', r'\def\overline#1{bad}'))
    assert '\\bad' not in extract_definitions(paper(r'\def\QQ{\mathbb{Q}} \def\bad{\QQ + 1}'))
    assert '\\bad' not in extract_definitions(paper(r'\newcommand{\QQ}[1]{#1} \def\bad{\overline{\QQ}}'))
    assert extract_definitions(paper(r'\catcode`\@=11 \def\QQ{\mathbb{Q}} \def\barQ{\overline{\QQ}}')) == {}
    assert extract_definitions(paper(r'\def\QQ{\mathbb{Q}} \def\barQ{\overline{\QQ}}', r'\scantokens{\def\QQ{bad}}')) == {}


def test_readonly_scan_requires_matching_source_paper_and_improved_rendering(tmp_path):
    import hashlib
    import sqlite3
    from scripts.research_macro_scan_l188 import analyze

    site, editorial, cache = tmp_path / 'site.sqlite', tmp_path / 'editorial.sqlite', tmp_path / 'cache'
    cache.mkdir()
    (cache / '2401.00001.tex').write_text(paper(r'\newcommand{\A}{\mathfrak{A}}'), encoding='utf-8')
    statement = r'Original notation $\A$.'
    statement_hash = hashlib.sha256(statement.encode()).hexdigest()
    draft = '<!-- problem-markdown-v1 -->\n## Title\n\n' + statement + r' Code: `\A`.'
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT);')
        db.execute('INSERT INTO problems VALUES(?,?)', ('p1', statement))
        db.execute('INSERT INTO sources VALUES(?,?)', ('p1', 'https://arxiv.org/abs/2401.00001'))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,markdown TEXT,source_hash TEXT,
            draft_source_hash TEXT,status TEXT,in_source INTEGER);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,fallbacks INTEGER,warning INTEGER);''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)', ('p1', 1, draft, statement_hash, statement_hash, 'pending_review', 1))
        db.execute("ALTER TABLE editorial ADD COLUMN title TEXT DEFAULT 'Title'")
        db.execute('INSERT INTO editorial_math_audit VALUES(?,?,?,?)', ('p1', 1, 1, 1))
    before = editorial.read_bytes()
    report = analyze(site, editorial, cache)
    assert report['examined'] == 1 and len(report['candidates']) == 1
    candidate = report['candidates'][0]
    assert candidate['uid'] == 'p1' and candidate['before_fallbacks'] == 1 and candidate['after_fallbacks'] == 0
    assert candidate['definitions'] == {'\\A': '{\\mathfrak{A}}'}
    assert editorial.read_bytes() == before
    from scripts.research_body_math_scan_l188 import scan as scan_body
    body_audit = tmp_path / 'body-audit.sqlite'
    scan_body(site, editorial, body_audit)
    assert len(analyze(site, editorial, cache, body_audit=body_audit)['candidates']) == 1
    with sqlite3.connect(editorial) as db:
        db.execute("UPDATE editorial SET markdown=markdown || ' changed' WHERE uid='p1'")
    assert analyze(site, editorial, cache, body_audit=body_audit)['candidates'] == []
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET markdown=? WHERE uid=?', (draft, 'p1'))
    with sqlite3.connect(body_audit) as db:
        db.execute("UPDATE scan_manifest SET renderer_sha256='old'")
    import pytest
    with pytest.raises(ValueError, match='audit'):
        analyze(site, editorial, cache, body_audit=body_audit)
    with sqlite3.connect(site) as db:
        db.execute('UPDATE problems SET statement=? WHERE problem_uid=?', ('Changed statement', 'p1'))
    assert analyze(site, editorial, cache)['candidates'] == []


def test_readonly_scan_does_not_infer_macros_not_present_in_original(tmp_path):
    import hashlib
    import sqlite3
    from scripts.research_macro_scan_l188 import analyze

    site, editorial, cache = tmp_path / 'site.sqlite', tmp_path / 'editorial.sqlite', tmp_path / 'cache'
    cache.mkdir()
    (cache / '2401.00001.tex').write_text(paper(r'\newcommand{\A}{\mathfrak{A}}'), encoding='utf-8')
    statement = 'Original text without that notation.'
    source_hash = hashlib.sha256(statement.encode()).hexdigest()
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT);')
        db.execute('INSERT INTO problems VALUES(?,?)', ('p1', statement))
        db.execute('INSERT INTO sources VALUES(?,?)', ('p1', 'https://arxiv.org/abs/2401.00001'))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,markdown TEXT,source_hash TEXT,
            draft_source_hash TEXT,status TEXT,in_source INTEGER);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,fallbacks INTEGER,warning INTEGER);''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?)', ('p1', 1, '<!-- problem-markdown-v1 -->\n## Title\n\n$\\A$', source_hash, source_hash, 'pending_review', 1))
        db.execute("ALTER TABLE editorial ADD COLUMN title TEXT DEFAULT 'Title'")
        db.execute('INSERT INTO editorial_math_audit VALUES(?,?,?,?)', ('p1', 1, 1, 1))
    assert analyze(site, editorial, cache)['candidates'] == []
