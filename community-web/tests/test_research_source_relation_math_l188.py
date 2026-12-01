import pytest

from scripts.research_source_relation_math_l188 import delimit, delimit_scripted
from site_app.problem_editorial_store import MARKER


def text(body):
    return MARKER + '\n## Topic\n\n' + body


def test_only_isolated_source_relations_are_delimited():
    before = text('For n = 2 and ε > 0, let u = F on Y. Existing $p=1$ stays.')
    after, added = delimit(before)
    assert added == ['n = 2', 'ε > 0', 'u = F']
    assert after == text('For $n = 2$ and $ε > 0$, let $u = F$ on Y. Existing $p=1$ stays.')
    assert after.replace('$n = 2$', 'n = 2').replace('$ε > 0$', 'ε > 0').replace('$u = F$', 'u = F') == before


def test_partial_expressions_and_ambiguous_contexts_are_skipped():
    before = text('Keep V = k·z, Γ = Ω∖Λ, f = ρ̂, q = q₋+q₊, S = S′, Y = X x X, b = -4 lim(t), b = -4 lim_{T} f(T), dim_C M = 2, x = y + z, x = y/z, A = B^2, and A < B < C. Use n = 2.')
    after, added = delimit(before)
    assert added == ['n = 2']
    assert after == before.replace('n = 2', '$n = 2$')


def test_brackets_links_and_existing_math_are_not_guessed():
    before = text('Use (n = 2) or $p=1$; q = 3.')
    after, added = delimit(before)
    assert added == ['q = 3'] and '(n = 2)' in after and '$p=1$' in after
    with pytest.raises(ValueError):
        delimit(text('See https://example.test/a?x=2 for details.'))


def test_scripted_relations_are_complete_and_old_profile_stays_stable():
    before = text('Let k = F_q be a field. Suppose d_1 = 1, c_1 = 0, and n ≥ 2.')
    after, added = delimit_scripted(before)
    assert added == ['k = F_q', 'd_1 = 1', 'c_1 = 0']
    assert '$n ≥ 2$' not in after
    assert delimit(before)[1] == ['n ≥ 2']


def test_scripted_partial_products_and_prose_operators_are_skipped():
    before = text('Keep m_ε = ε^α m₁, D = D_1 union D_2, V = Z^d minus I, N_0 = N intersect G_0, M_n = W_1 glued to W_2, G = G_n x G_{n+1}, X = X_1 x ... x X_k, V=H_1 cap H_2, x_n = 2 n pi, β < β_0 ≈ 1, deg c_2 = 2, A_i = B_j + C, and x_i = y_j. Then z_1 = 0.')
    after, added = delimit_scripted(before)
    assert added == ['x_i = y_j', 'z_1 = 0']
    assert after == before.replace('x_i = y_j', '$x_i = y_j$').replace('z_1 = 0', '$z_1 = 0$')
