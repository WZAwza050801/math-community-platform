# L188 × Left to Solve 全量对齐报告

- 上游：**62670** 条（lefttosolve.com `/api/problems`，抓取时间 2026-12-02）
- 本库：**12786** 条
- 匹配成功：**20** 条（0.16%）
- 上游被覆盖：**19** / 62670
- 方式分布：{'title_exact': 12, 'title_fuzzy': 8}

## 上游来源分布（Top 10）

| 来源 | 条数 |
|---|---:|
| MathOverflow (not formalized) | 35738 |
| OEIS conjectures (not formalized) | 18403 |
| arXiv abstracts (not formalized) | 3353 |
| Erdős Problems | 2068 |
| Wikipedia | 614 |
| OEIS | 461 |
| Mathematics Stack Exchange (not formalized) | 392 |
| Wikipedia list (not formalized) | 323 |
| Open Problem Garden | 316 |
| Green's 100 Open Problems | 284 |

## 匹配样例（前 25 条）

| 我们的题 | 上游 | 来源 | 难度 | 方式 |
|---|---|---|---:|---|
| Green's Conjecture | Green's conjecture | Wikipedia list (no | 60 | title_exact |
| Sogge's local smoothing conjecture | Sogge's local smoothing conjecture | Wikipedia (not for | 90 | title_exact |
| The Hilbert–Smith Conjecture | Hilbert–Smith conjecture | Hilbert's Problems | 78 | title_fuzzy |
| Thomas-Yau Conjecture | Thomas–Yau conjecture | Wikipedia (not for | 90 | title_exact |
| Chowla's Conjecture | Chowla's Conjecture | Wikipedia | 60 | title_exact |
| Bombieri-Lang Conjecture | Bombieri–Lang conjecture | Wikipedia list (no | 60 | title_exact |
| Borel Conjecture | Borel conjecture | Wikipedia list (no | 60 | title_exact |
| Leopoldt's Conjecture | Leopoldt's conjecture | Wikipedia list (no | 60 | title_exact |
| The Nearby Lagrangian Conjecture | Nearby Lagrangian conjecture | Wikipedia list (no | 60 | title_fuzzy |
| Zilber-Pink Conjecture | Zilber–Pink conjecture | Wikipedia list (no | 60 | title_exact |
| Status of Resolution of Singularities in Pos | Resolution of singularities in positive char | Wikipedia | 59 | title_fuzzy |
| The Erdős–Szekeres Conjecture | Erdös-Szekeres conjecture | Open Problem Garde | 78 | title_fuzzy |
| The Grothendieck--Katz $p$-curvature Conject | Grothendieck–Katz p-curvature conjecture | Wikipedia list (no | 60 | title_fuzzy |
| Potential Automorphy of GSp_4-type Abelian V | Potential automorphy of abelian varieties | MathOverflow (not  | 55 | title_fuzzy |
| Mahler's Conjecture | Mahler's conjecture | Wikipedia list (no | 60 | title_exact |
| Fujita Conjecture | Fujita conjecture | Wikipedia list (no | 60 | title_exact |
| The Weight-Monodromy Conjecture | Weight monodromy conjecture | Wikipedia list (no | 60 | title_fuzzy |
| Chowla's Conjecture | Chowla's Conjecture | Wikipedia | 60 | title_exact |
| Birch-Swinnerton-Dyer Conjecture | Birch and Swinnerton-Dyer conjecture | Wikipedia list (no | 60 | title_fuzzy |
| Novikov Conjecture | Novikov conjecture | Wikipedia list (no | 60 | title_exact |

## 结论

- 两库交集有限：匹配率 0.16%。上游以 OEIS／Erdős／Millennium 为主，本库以论文陈述为主，覆盖的是不同来源。
- 未覆盖的上游题目 62651 条已导出 `lts-gap.csv`，可作为将来补库的候选，导入前需逐条确认来源许可。
- 匹配为“同一问题”的候选，不构成数学等价性证明；`title_fuzzy` 需人工抽查。
