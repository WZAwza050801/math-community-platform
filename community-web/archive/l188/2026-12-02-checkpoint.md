# L188 检查点归档 · 2026-12-02（站点 5,331 条）

本文件是可入库的归档摘要；体积较大的交付物（`manifest.csv`、`index.html`、`delivery.json` 等）留在
`community-web/L188-private-qa/agent-editorial/`（该目录被 `.gitignore` 忽略，属于本地私有工作区）。

## 1. 站点状态

| 项目 | 值 |
|---|---|
| 逐条编写稿 | **5,331** |
| 覆盖 | 12,786 规范问题的 41.7% |
| 未分类稿 | 921 |
| 正文回退 | 300 份 / 866 处 |
| 原库陈述警告 | 311 |
| 已完成方向 | **174** / 806 |
| 服务 | `127.0.0.1:18888`，健康 200 |

## 2. 本日两次写入（结构补全 → 改写）

### 第一笔：59 条（53A10 / 52C17 / 46L10）

- `bundle-structure12-all.json`（59 项，169,017 字节）
- filter 59/59 → render 59/59 → **apply 59** → 重放 **0**
- 备份 `verified-v283-after-structure12`；扫描 v109 / v79 / v57

### 第二笔：81 条（14F20 / 83C57 / 53C55 / 53D35 / 28A80）

- `bundle-structure13-all.json`（81 项，266,943 字节）
- filter 81/81 → render 81/81 → **apply 81** → 重放 **0**
- 备份 `verified-v284-after-structure13`；扫描 v110 / v80 / v58

## 3. 实机抽查（两笔各一页）

| UID | 公式 | 错误 | 警告 | 溢出 | 小节 |
|---|---:|---:|---|---|---:|
| `op-2026-004531`（53A10，第一笔） | 24 | 0 | 无 | 无 | 4 |
| `op-2026-000005`（14F20，第二笔） | 5 | 0 | 无 | 无 | 4 |

两页标签均为「逐条编写稿（代理）· 待数学核对」。

## 4. 运维要点（本日踩坑与绕行）

1. **SSH 被 VPN 劫持**：`iKuuuVPN` 接管 `10.70.225.223` 默认路由，表现为 `ping` 通、TCP 22 可连而
   banner 超时。免提权绕行：
   - `ssh -b 10.197.81.192 -o BatchMode=yes node01 "<cmd>"`
   - `scp -o BindAddress=10.197.81.192 <local> node01:<remote>`
2. **不要用 PowerShell 管道传 JSON**：169,017 字节被写成 176,773 字节并触发 `JSONDecodeError`；
   用 `scp` 并复验字节数/条目数。
3. **手写候选包必须补齐字段**：`candidate_sha256`、`model=deepseek-flash`、
   `source_check=source_summary_compared_not_expert_review`、`generation_usage.kind=agent_editorial_wave1`，
   否则报 `Invalid candidate fields` 或交付清单漏计。
4. **`##` 标题必须与 `title` 逐字一致**，否则 assemble 整批丢弃。

## 5. 迁移包

- `portable-v55`（460 MiB）基于 `verified-v283` 构建并完成 `verify` + 同机恢复检查；
  **早于第二笔 81 条**，下次以 `verified-v284` 重建 v56。

## 6. 未完成项

- 人工数学审核：`research_reviews` / `research_card_reviews` / `research_card_draft_reviews` 均为 **0**。
- 分类签字：high 655 条、medium 强候选 478 条，签字 0，回填计划为空。
