import pytest
from site_app.problem_editorial_latex import apply_replacements


def test_only_changes_unique_reported_formula_and_preserves_other_text():
    text = 'Before $\\C$ after $y$.'
    assert apply_replacements(text, ['$\\C$'], [{'old': '$\\C$', 'new': '$\\mathbb{C}$'}], {'\\C': '\\mathbb{C}'}) == 'Before $\\mathbb{C}$ after $y$.'
    with pytest.raises(ValueError):
        apply_replacements(text, ['$\\C$'], [{'old': '$y$', 'new': '$z$'}])
    with pytest.raises(ValueError):
        apply_replacements(text, ['$\\C$'], [{'old': '$\\C$', 'new': 'new prose'}])
    with pytest.raises(ValueError):
        apply_replacements(text, ['$\\C$'], [{'old': '$\\C$', 'new': '$\\mathbb{C}$'}])
    with pytest.raises(ValueError):
        apply_replacements('$x$ and $x$', ['$x$'], [{'old': '$x$', 'new': '$z$'}])
