# L184-HI 离线快照差异实验

2026-12-01。Windows、Python 3.12.13、v6 冻结代码、pytest/TestClient 和系统临时合成 SQLite；未连接活动演示或真实数据，也未接入部署或回退流程。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W7-离线差异实验 | 检出快照后的站务撤权和新增写入，且不授权回退 | 真实站务 API 对合成数据分别撤楼、撤主题，随后新增合成回复；比较在线备份所得的独立快照，两例均发现 `posts` 与 `topics` 差异，结果不含测试正文或理由，`rollback_ready` 恒为 `false` | v6 TestClient、临时合成 SQLite | [比较器](rollback-diff-hi-compare.py)、[专项测试](rollback-diff-hi-test.py)、[撤权风险实验](rollback-revocation-hh-record.md) | 仅表级差异，不能识别具体冲突或自动合并；真实数据、所有权限、跨库一致和缓存未验，安全回退未通过 |
| W7-比较边界 | 只比较两份独立离线副本，不可比较时拒绝 | 比较结构、选定头信息与各表行哈希多重集，保留重复行数量；等同、数据变化、角色撤除、附件字节、结构变化、sidecar、损坏库、上限、同文件及模拟文件变化均有合成测试。HI 与 HH 合计 **12 passed / 1 warning** | 冻结环境 `.venv`，禁用 pytest 缓存 | [专项测试](rollback-diff-hi-test.py)、[HH 测试](rollback-revocation-hh-test.py) | 输出表名及行数仍可能敏感；尚未验证真实库规模、特殊 schema 或所有异常；不得作为实际回退门禁 |

输入必须是**已核实停写、各自一致、彼此独立的离线 SQLite 快照**，不是活动数据库。应使用 SQLite 在线备份等适当方式生成副本；无 WAL、SHM、journal 文件以及前后文件摘要相同，均不能证明所有写入者已停或排除竞态。比较器使用 `mode=ro&immutable=1`、`query_only`、`trusted_schema=OFF` 和完整性检查；读取前后检查文件大小、时间、摘要及 sidecar。每张表通过带类型和长度编码的行 SHA-256 多重集统计差异，单行长度限制 25 MiB，每表不同哈希限制 200,000，达到不支持条件应视为不可比较。哈希比较不是语义审计，且不证明运行代码、权限、其他数据库、外部附件或缓存一致。

CLI 比较未发现差异返回 0，发现差异返回 1，输入不可比较返回 2；**任何结果包括 0 均不授权回退**。数据库完整性与本工具没有发现差异，都不等于安全。真实回退仍需停写和在途事务核实、独立一致备份、快照后撤权及其他写入的完整对账、冲突处理和隔离验证；当前没有可对外使用的无损回退方案。

复测命令，在 `_scratch/l184-web-frozen-v6/community-web` 执行：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH=(Get-Location).Path
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q "D:\数学研究平台开发\community-web\docs\tuesday-demo\rollback-diff-hi-test.py" "D:\数学研究平台开发\community-web\docs\tuesday-demo\rollback-revocation-hh-test.py"
```

2026-12-01 复测：12 passed / 1 warning，5.41 秒；警告为现有 Starlette TestClient 使用 `httpx` 的弃用提示。比较器 SHA-256 `FDDD5DA9F70F1722D56E5C0E6B08E40BAFF382DAAA4EF65669C84AB70A40B614`；测试 SHA-256 `2E0DFCCBB926560D549929A2E630C9319AB0D8519E655ED0CB83AD00F0B86E3B`。摘要不是整个 v6 快照或活动进程的版本证明。
