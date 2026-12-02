# L188 检查点归档 · 2026-12-02（站点 5,410 条）

本文件是可入库的归档摘要；体积较大的交付物留在 `community-web/L188-private-qa/agent-editorial/`
（该目录被 `.gitignore` 忽略，属于本地私有工作区）。

## 1. 站点状态

| 项目 | 值 |
|---|---|
| 逐条编写稿 | **5,410** |
| 覆盖 | 12,786 规范问题的 42.3% |
| 未分类稿 | 921 |
| 正文回退 | 300 份 / 866 处 |
| 原库陈述警告 | 314 |
| 已完成方向 | **197** / 806（未开始 102） |
| 服务 | `127.0.0.1:18888`，健康 200 |

## 2. 本日写入

| 批次 | 条数 | 备份 | 扫描 |
|---|---:|---|---|
| 结构补全 12（53A10/52C17/46L10） | 59 | `verified-v283` | v109/v79/v57 |
| 结构补全 13（14F20/83C57/53C55/53D35） | 81 | `verified-v284` | v110/v80/v58 |
| 结构补全 14（14E30/57K31/81Q10/46L05 等） | 79 | `verified-v287` | v111/v81/v59 |

每批均：filter → render → 停写 → apply → 立刻备份 → 重放（新增 0）→ 重扫 → 重启 → 健康检查。

## 3. 外部对齐：Left to Solve

- 对方公开 API 共 **62,670** 条；本库 12,786 条匹配得**同一问题 20 条**、**同来源论文 23 条**。
- 落库：`metadata-active.sqlite` 新增表 `external_crossref`（43 行），备份 `verified-v285-before-lts-crossref`。
- 缺口 62,651 条导出为 `lts-gap.csv`；补库建议见 `2026-12-02-lts-import-plan.md`。
- 未导入对方任何题目。

## 4. 迁移包

- `portable-v56`（460 MiB）基于 `verified-v286`（含 `external_crossref`），`verify` 与同机恢复检查通过。
- 它早于结构补全 14 的 79 条，下次以 `verified-v287` 重建 v57。

## 5. 运维要点

1. **SSH 被 VPN 劫持**：`iKuuuVPN` 接管 `10.70.225.223` 路由，`ping` 通但 SSH banner 超时。免提权绕行：
   `ssh -b 10.197.81.192`、`scp -o BindAddress=10.197.81.192`。
2. **不要用 PowerShell 管道传 JSON**（编码会被改写）；用 `scp` 并复验字节数。
3. **手写候选包**必须含 `candidate_sha256`／`model`／`source_check`／`generation_usage.kind`，且
   `manual_changes` 每项 ≤200 字符、≤20 项，否则 `apply` 报 `Invalid candidate fields`。
4. **`##` 标题必须与 `title` 逐字一致**，否则 assemble 整批丢弃。

## 6. 未完成项

- 人工数学审核：三张审校表均为 **0**。
- 分类签字：high 655 条、medium 强候选 478 条，签字 0，回填计划为空。
