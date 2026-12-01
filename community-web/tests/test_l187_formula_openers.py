from site_app.problem_editorial_l187 import restore_openers, verified_openers, restore_inline_double, expand_recorded_macros


def test_restores_only_exact_tab_damage_and_validated_formula_openers():
    old = 'Before $\text{dim} X$ after.'
    candidate, commands = restore_openers(old, 'original has no tabs')
    assert candidate == r'Before $\text{dim} X$ after.'
    assert verified_openers(candidate, commands, [r'\text{dim} X'])
    assert not verified_openers(candidate, commands, ['unrelated'])
    assert restore_openers(old, 'original\thas tab')[0] == old


def test_ambiguous_repeated_occurrence_is_not_changed():
    text = '$\text{a}$ and $\text{b}$'
    assert restore_openers(text, 'source')[0] == text


def test_double_escape_only_in_recognized_inline_formulas():
    inline = r'x \\ge 2'
    display = r'\begin{aligned} a \\to b \end{aligned}'
    text = '$' + inline + '$ and $$' + display + '$$'
    assert restore_inline_double(text, 'x >= 2', [inline]) == r'$x \ge 2$ and $$' + display + '$$'
    assert restore_inline_double(text, 'source has ' + r'\\', [inline]) == text
    assert restore_inline_double(text, 'x >= 2', [display]) == text


def test_expands_only_source_macros_in_unique_failed_formula():
    source = r'Prose \Q and $x\in\Q$ then $\other$.'
    assert expand_recorded_macros(source, [r'$x\in\Q$'], {r'\Q': r'\mathbb{Q}'}) == r'Prose \Q and $x\in\mathbb{Q}$ then $\other$.'
    duplicate = r'$\Q$ and `$\Q$`'
    assert expand_recorded_macros(duplicate, [r'$\Q$'], {r'\Q': r'\mathbb{Q}'}) == duplicate
    assert expand_recorded_macros(r'$\Q$ and $\Q$', [r'$\Q$', r'$\Q$'], {r'\Q': r'\mathbb{Q}'}) == r'$\mathbb{Q}$ and $\mathbb{Q}$'
