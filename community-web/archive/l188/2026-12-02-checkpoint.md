# L188 检查点归档 · 2026-12-02（站点 5,250 条）

本文件是可入库的归档摘要；体积较大的交付物（`manifest.csv`、`index.html`、`delivery.json` 等）留在
`community-web/L188-private-qa/agent-editorial/`（该目录被 `.gitignore` 忽略，属于本地私有工作区）。

## 1. 站点状态

| 项目 | 值 |
|---|---|
| 逐条编写稿 | **5,250** |
| 覆盖 | 12,786 规范问题的 41.1% |
| 未分类稿 | 921 |
| 正文回退 | 301 份 / 866 处 |
| 原库陈述警告 | 311 |
| 已完成方向 | **171** / 806 |
| 服务 | `127.0.0.1:18888`，健康 200 |

## 2. 本轮写入（结构补全 → 改写）

| 方向 | 条数 |
|---|---:|
| 52C17 | 65 / 65 |
| 46L10 | 55 / 55 |
| 53A10 | 50 / 50 |
| 合计本批 | **59** |

- 候选包：`bundle-structure12-all.json`（59 项，169,017 字节）
- 写入结果：filter 59/59 → render 59/59 → **apply 59** → 重放 **新增 0**
- 备份：`verified-v283-after-structure12`
- 扫描：`body-audit-v109` / `numeric-hints-v79` / `title-math-v57`

## 3. 实机抽查

`op-2026-004531`（53A10，本轮新写入）：24 个公式、0 个 `.katex-error`、无可见警告、无横向溢出、
4 个小节、标签「逐条编写稿（代理）· 待数学核对」。

## 4. 运维要点（本轮踩坑）

1. **SSH 被 VPN 劫持**：`iKuuuVPN` 接管 `10.70.225.223` 的默认路由，表现为 `ping` 通、TCP 22 可连但
   banner 超时。绕行方式（无需管理员）：
   - `ssh -b 10.197.81.192 -o BatchMode=yes node01 "<cmd>"`
   - `scp -o BindAddress=10.197.81.192 <local> node01:<remote>`
2. **不要用 PowerShell 管道传 JSON**：`Get-Content -Raw | ssh ... "cat > f"` 会把 169,017 字节写成
   176,773 字节并触发 `JSONDecodeError`；用 `scp` 并复验字节数与条目数。
3. **手写候选包必须补齐字段**：`candidate_sha256`、`model=deepseek-flash`、
   `source_check=source_summary_compared_not_expert_review`、`generation_usage.kind=agent_editorial_wave1`，
   否则 `apply` 报 `Invalid candidate fields` 或交付清单漏计。
4. **`##` 标题必须与 `title` 字段逐字一致**，否则 assemble 整批丢弃。

## 5. 未完成项

- 人工数学审核：`research_reviews` / `research_card_reviews` / `research_card_draft_reviews` 均为 **0**。
- 分类签字：high 655 条、medium 强候选 478 条，签字 0，回填计划为空。
- 迁移包：`portable-v54` 早于本轮 59 条，下次以 `verified-v283` 重建 v55。
