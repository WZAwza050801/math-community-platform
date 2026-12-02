# 补库候选与分阶段建议（Left to Solve → 本库）

- 上游未覆盖条目：**62651** 条（详见 `lts-gap.csv`）
- 原则：不整库导入；按来源分批、逐条确认许可与“是否属于本库口径（论文陈述/具名猜想）”。

## 按来源分布

| 来源 | 条数 | 建议 |
|---|---:|---|
| MathOverflow (not formalized) | 35737 | 缓：问答体，需改写为规范陈述 |
| OEIS conjectures (not formalized) | 18403 | 缓：整数序列猜想，需另行定义口径 |
| arXiv abstracts (not formalized) | 3353 | 优先：与本库同源，可补 3,353 条候选 |
| Erdős Problems | 2068 | 待定 |
| Wikipedia | 612 | 优先：具名猜想，人工确认后入库 |
| OEIS | 461 | 待定 |
| Mathematics Stack Exchange (not formalized) | 392 | 待定 |
| Open Problem Garden | 315 | 待定 |
| Wikipedia list (not formalized) | 311 | 优先：具名猜想清单，人工确认后入库 |
| Green's 100 Open Problems | 284 | 待定 |
| Papers | 180 | 待定 |
| Erdős Problems (not formalized) | 116 | 待定 |

## 建议节奏

1. **第一批（小、稳）**：Millennium 7 + Hilbert 23 + Wikipedia 具名猜想，人工逐条确认后入库。
2. **第二批**：arXiv 3,353 条，按 MSC 分方向抽检后分批导入，保留 `origin_arxiv_id` 与 LTS id。
3. **暂不导入**：MathOverflow（问答体，需重写）与 OEIS（序列猜想，口径不同）。

> 任何导入都必须保留来源、写入 `external_crossref`，并在回执中记录批次与回滚备份。
