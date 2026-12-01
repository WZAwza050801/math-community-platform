# L184-EC 原型实验接口保护核验

2026-11-30，范围是独立 `ai_math_recommend` 的默认关闭 PostgreSQL 发布实验，不是社区站点正式服务。

## 请求行为

每次实验性的公开列表、抽取、详情、发布和撤下请求在同一数据库会话中检查 Alembic 版本、四张历史表的触发器、事件、启用方式、函数所属 schema 和函数正文。数据库不可用、版本不匹配、触发器失效或定义被替换时返回通用 503；实验开关关闭、身份及现有发布门禁不变。辅助函数由迁移检查和接口共享；直接调用内部服务函数不会自动经过接口检查。

检查前以 `ROW EXCLUSIVE NOWAIT` 锁定四张历史表，持有到请求事务结束。PostgreSQL 的 [ALTER TABLE 文档](https://www.postgresql.org/docs/17/sql-altertable.html)指出禁用触发器需要 `SHARE ROW EXCLUSIVE`；两种锁冲突。并发持锁时旧请求可结束，后来的冲突请求快速失败，不等待结构修改。普通插入仍可并行。此前误以为 `ACCESS SHARE` 能阻止禁用触发器，隔离并发测试证明不能，已改正。

该锁有明确代价：[PostgreSQL LOCK 文档](https://www.postgresql.org/docs/17/sql-lock.html)规定 `ROW EXCLUSIVE` 需要对每表有 INSERT、MAINTAIN 或其他适用权限，纯 SELECT 的数据库角色会被拒绝。合成 PostgreSQL 17 分别验证了纯 SELECT 角色拒绝、另授 MAINTAIN 或 INSERT 后检查通过；这不是建议给只读服务授予这些权限，MAINTAIN 也带有数据库维护能力，实际角色及安全部署仍需另行设计。迁移检查也复用该锁；迁移本身需要可信的数据库所有者并应在维护窗口进行。

锁表**不能**阻止数据库所有者在请求期间替换触发器函数。以单独事务实测，合成数据库所有者可在已持锁时执行函数替换；测试事务随后回滚并复核保护。[复现脚本](public-guard-owner-race.py) · [结果](public-guard-owner-race-v1.json)。因此此功能只是默认关闭实验的防误配置措施，不能替代数据库迁移身份与运行身份分离，也不能抵御所有者或超级用户。当前应用仍使用单一数据库连接配置，身份分离尚未接入；真实授权、在途撤下及缓存失效也未完成。

## 速度与验证

同一 Windows 本机、PostgreSQL 17.12 回环实例、相同热连接，依次测量保护检查各 30 次，不含 HTTP、真实网络或并发：

| 实现 | 每次 SQL 语句数 | 中位数 | 样本第 29 位 |
| --- | ---: | ---: | ---: |
| 逐表检查，无表锁 | 6 | 4.773 ms | 8.401 ms |
| 合并目录检查，含 `ROW EXCLUSIVE NOWAIT` | 2 | 1.442 ms | 1.674 ms |

后者多做了一次锁表，故并非完全相同行为的纯性能对比；样本数有限，仅用于说明本机开销，不能推断生产尾延迟或远程网络收益。[基线](public-guard-benchmark-before.json) · [最终样本](public-guard-benchmark-final.json) · [脚本](public-guard-benchmark.py)。1 万条合成公开快照的搜索/抽取全量扫描基线另见 [L184-EB](public-immutability-record.md)。

- 隔离 PostgreSQL 实际接口验证：触发器停用、函数被替换、触发条件为假、只保护指定列或迁移版本不匹配时拒绝；恢复后读取可用；已检查的请求保持期间，并发停用触发器超时，已有排他表锁时新请求返回 503；正常发布、撤下和备份恢复仍通过。
- 最终 PostgreSQL 实际接口、迁移和备份恢复 **3 passed**；随后补充只读、MAINTAIN 和 INSERT 三种角色权限检查，实际接口专项再次 **1 passed**。原型全量 **311 passed / 6 skipped**，两条依赖弃用提示；全量中的 PostgreSQL 专项按环境跳过，上述结果来自单独的隔离实例。新加角色权限用例在全量收集后单独运行。
- SQLite 只验证迁移和旧路由失败回退，不支持实验公开发布。没有验证真实数据库、受管理身份、实体设备或公共部署；不能由此判断 A0 整体通过。实例 `cluster-v36` 的本轮进程 PID 44896 已在核对目录、端口及无活动测试连接后停止，合成库保留。
