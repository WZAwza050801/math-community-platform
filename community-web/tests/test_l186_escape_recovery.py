from site_app.problem_editorial_escape import recover


def test_only_repairs_supported_damaged_commands_inside_failed_math():
    draft = 'Literal outside \b and $x$ and ' + r'$\beta + ' + '\b' + 'eta + \f' + 'rac{x}{y}$.'
    old = r'$\beta + ' + '\b' + 'eta + \f' + 'rac{x}{y}$'
    fixed = recover(draft, 'Source has no controls', [old])
    assert fixed == draft.replace(old, r'$\beta + \beta + \frac{x}{y}$')
    assert recover(draft, 'Original has \b', [old]) != fixed
    assert recover('$\b' + 'ogus$', 'source', ['$\b' + 'ogus$']) == '$\b' + 'ogus$'


def test_recovers_lost_tab_escapes_without_modifying_prose():
    formula = '$' + '\t' + 'ext{dim} + ' + '\t' + 'heta$'
    text = '\t' + 'ext{prose} ' + formula
    assert recover(text, 'source', [formula]) == '\t' + 'ext{prose} ' + r'$\text{dim} + \theta$'


def test_recovers_standard_size_commands_without_guessing_other_names():
    formula = '$' + '\b' + 'igl( x ' + '\b' + 'igr) + ' + '\b' + 'ullet + ' + '\b' + 'igphi$'
    assert recover(formula, 'source', [formula]) == r'$\bigl( x \bigr) + \bullet + ' + '\b' + 'igphi$'


def test_repeated_repairs_require_every_occurrence_to_be_a_parsed_failure():
    bad = '$' + '\b' + 'eta$'
    text = bad + ' and ' + bad
    assert recover(text, 'source', [bad, bad], [bad, bad]) == r'$\beta$ and $\beta$'
    assert recover(text + ' `' + bad + '`', 'source', [bad, bad], [bad, bad]) == text + ' `' + bad + '`'
