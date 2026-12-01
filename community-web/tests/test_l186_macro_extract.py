from site_app.problem_macro_extract import extract


def test_requires_explicit_unique_uncommented_preamble_definition():
    text = r'''\documentclass{article}
% \newcommand{\Q}{\mathbb{P}}
\newcommand{\Q}{\mathbb{Q}}
\def\C{\mathbb{C}}
\DeclareMathOperator{\Aut}{Aut}
\begin{document}
\newcommand{\Z}{\mathbb{Z}}
'''
    assert extract(text, ['\\Q', '\\C', '\\Aut', '\\Z']) == {
        '\\Q': '\\mathbb{Q}', '\\C': '\\mathbb{C}', '\\Aut': '\\operatorname{Aut}'}
    assert extract(text.replace('\\begin{document}', '\\renewcommand{\\Q}{\\mathbb{P}}\n\\begin{document}'), ['\\Q']) == {}
    assert extract(text + '\\renewcommand{\\Q}{\\mathbb{P}}\n', ['\\Q']) == {}
    assert extract(text + '\\documentclass{article}', ['\\Q']) == {}
    assert extract(text.replace('\\mathbb{Q}', '\\href{bad}{Q}'), ['\\Q']) == {}


def test_simple_font_shorthand_is_normalized_without_guessing():
    text = r'''\documentclass{article}
\newcommand{\C}{{\mathbb C}}
\newcommand{\Q}{\ensuremath{\mathbb{Q}}}
\def\F{\mathbf {F}}
\begin{document}
'''
    assert extract(text, ['\\C', '\\Q', '\\F']) == {
        '\\C': '\\mathbb{C}', '\\Q': '\\mathbb{Q}', '\\F': '\\mathbf{F}'}
