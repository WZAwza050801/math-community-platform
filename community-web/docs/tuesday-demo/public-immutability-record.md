# L184-EB 原型发布记录保护与规模基线

2026-11-30，范围是独立 `ai_math_recommend` 原型的默认关闭发布实验，不是 `community-web` 现有发布服务，也不是正式上线许可。

## 行为和边界

- `0011_public_append_only` 为卡片历史版本、审校绑定、公开修订和撤下审计安装防修改触发器；PostgreSQL 拒绝 UPDATE、DELETE、TRUNCATE，SQLite 拒绝对已有行的 UPDATE、DELETE。公开指针仍可切换，用于发布和撤下。已有记录时迁移拒绝降级移除保护，空库可降级。SQLite 作为单文件数据库，文件写入者可绕过或删除触发器，不构成独立用户安全边界。
- PostgreSQL 语句级触发器设置为 ALWAYS，包含会话处于 replica 模式的写入；迁移命令会检查触发器的存在、事件、启用状态及函数定义。相关行为见 [PostgreSQL CREATE TRIGGER](https://www.postgresql.org/docs/17/sql-createtrigger.html) 和 [ALTER TABLE](https://www.postgresql.org/docs/17/sql-altertable.html)。
- 保护不能阻止表所有者或超级用户禁用或改写触发器，也不能阻止有 INSERT 权限的角色伪造新记录。[PostgreSQL 权限说明](https://www.postgresql.org/docs/17/ddl-priv.html)明确所有者掌握修改对象的权力。当前应用未配置独立的迁移角色和运行角色，也未在应用启动或请求时自动核对触发器；`alembic upgrade head` 的检查不能替代运行时监控、最小权限、不可抵赖签名或正式安全审核。默认关闭的实验路由不能用于真实数据或公网。

## 实测

- 全新 PostgreSQL 17.12 回环实例 `cluster-v36`、端口 25436、独立合成库和测试角色。普通非所有者角色即使被授予 UPDATE、DELETE 和 TRUNCATE，四张受保护表的操作仍被拒绝，也不能禁用触发器；INSERT 和公开指针的切换在测试授权下可执行。模拟 replica 模式的删除被拒绝。测试还模拟所有者停用或替换保护函数，迁移检查拒绝继续；之后恢复保护并验证降级拒绝。[测试](../../../ai_math_recommend/tests/unit/test_public_immutability.py)。
- SQLite/迁移与 PostgreSQL 发布、撤下、`pg_dump`/`pg_restore` 联验 **35 passed**；恢复库的保护经迁移检查并实际拒绝修改。独立 PostgreSQL 最终角色测试另在 v5 合成库 **1 passed**。原型全套 **310 passed / 6 skipped**，两条依赖弃用提示；其 PostgreSQL 环境变量未开启，上述数据库专项单独执行。金标准结构校验 **30/30**，未修改金标准卡。
- 迁移既有库、生产角色分离、真实身份与人工批准未验证。测试用权限刻意包含宽泛写入，仅验证触发器行为，不是推荐部署授权。独立 PostgreSQL 进程 PID 40256 已在核对数据目录、端口及无活动测试连接后停止，测试库保留。

## 搜索与抽取的合成规模基线

在同一独立数据库实例直接插入合成公开投影；内容和审批均为测试数据，没有真实题卡或人工批准。逐次扩充至 100、1,000、10,000 条；每项先测一次，再测三次热缓存，以下为后三次中位数。只计同进程单客户端服务函数调用，不含 HTTP、浏览器或网络。

| 公开快照数 | 无匹配搜索 | 抽取 10 条 |
| --- | ---: | ---: |
| 100 | 6.83 ms | 5.90 ms |
| 1,000 | 45.49 ms | 45.56 ms |
| 10,000 | 446.85 ms | 417.14 ms |

结果与逐条完整性检查的全量扫描成本一致；三个热样本不足以得出尾延迟或并发结论。没有改变搜索、抽样算法或损坏时整次拒绝的规则，也没有声称性能优化。真实题卡大小、网络、并发、冷缓存和生产硬件均需另测。[可复查脚本](public-immutability-perf.py) · [原始记录](public-immutability-perf-v1.json)。
