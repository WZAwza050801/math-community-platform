# L184-HA：原型候选卡创建授权

2026-12-01，独立 `ai_math_recommend/apps/api` 工作树，基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加未提交改动；不是 `community-web`，未部署 v6/v7。只使用临时 SQLite、独立 PostgreSQL 合成身份和题卡，金标准仅读。对应领域模型 `docs/02_DOMAIN_MODEL_AND_SCHEMA.md`、ADR-004/012/017。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0 创建授权 | 认证之后撤权先提交则拒绝写入，事务持锁后撤权等待 | 会话撤销 401、角色撤销 403；写入期间撤权被锁阻塞 | 临时 SQLite 专项 9 passed；PostgreSQL 17.12 合成库专项 1 passed | [SQLite 测试](../../../ai_math_recommend/tests/unit/test_create_authorization_l184.py)、[PostgreSQL 测试](../../../ai_math_recommend/tests/unit/test_create_postgresql_l184.py) | 合成会话非真实 OIDC；外部 IdP 异步撤权及绕过应用的数据库写者不在保障范围 |
| A0 创建归属与门禁 | 创建者由服务端确定；不能夹带人工审校或自称已可发布 | 卡片 `audit.created_by` 和版本 `changed_by` 使用服务器身份；带审校或 `publishable=true` 的新卡返回 422；正文与其他非审计字段保留 | 同上；人工审校样例先通过 Schema 校验 | [实现](../../../ai_math_recommend/apps/api/app/routers/cards.py)、[ADR](../../../ai_math_recommend/docs/adr/ADR-017-experimental-version-bound-review.md) | 客户端 `created_at` 与模型记录仍未核验；旧数据历史不自动可信。旧客户端须改为后续提交版本绑定审校 |
| A0 创建原子性 | 新卡与版本快照同提交；异常和冲突不能留下部分记录 | SQLite 并发同题号仅一次 201、一次 409，保留一个版本；两库故障注入后无卡和快照；SQLite 提交前会话到期回滚，忙锁 503 | 临时 SQLite 和 PostgreSQL 合成库 | 同上 | PostgreSQL 同题号并发、提交前真实等待到期、数据库故障及多写者死锁排列未全面验证 |
| A0 回归 | 原型测试和金标准保持原有边界 | 创建、业务、授权和生命周期组合 42 passed；创建专项最终 9 passed；全量 359 passed / 8 skipped；金标准结构 30/30 | Windows、Python 3.13、临时 SQLite；原型虚拟环境额外引入系统 YAML 路径 | [全量日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/d16fa943a23bb0fdf97b5b48a15f0b8d/output.log)、[创建测试](../../../ai_math_recommend/tests/unit/test_create_authorization_l184.py)、[金标准校验器](../../../ai_math_recommend/scripts/validate_gold_set.py) | 全量收集后才新增 PostgreSQL 专项文件，故该专项单独运行且不计入全量；混合环境非锁定依赖，不证明许可或数学人工审核 |
| 私有演示 / 原方案 / 正式开放 | 三项分别判断 | 此项修复未部署；不能证明两条活动演示写路径或全部原方案通过，正式开放条件仍不足 | 隔离测试客户端与合成库 | [统一验收表](acceptance.md) | 真实账号与设备、实际部署、完整用户路径、种子审核和安全回退仍待验 |

首次隔离复现为 7 failed、1 error：会话和角色撤销后仍可创建、创建人可伪造、候选卡可自称可发布、写入未持撤权锁、过期后仍提交及忙锁异常；测试失败引发一次 TestClient teardown 错误。之后新增完整字段保留断言时，误用不存在的顶层 `evidence` 字段导致 1 failed、8 passed，改为比较全部非审计字段后专项 9 passed。

PostgreSQL 使用 `cluster-gv-v1` 的新库 `aimath_l184_create_ha_v1`；测试确认数据库名、集群名、路径与空库后运行 Alembic。测试连接为合成集群的数据库所有者，不代表生产最小权限；测试结束关闭集群，保留库供审计。首次启动误用默认 5432，进程随后被执行环境回收，没有创建数据库；之后明确指定 127.0.0.1:25440 并在同一会话内启动、测试和关闭。

源码 SHA-256：`routers/cards.py` `AA9AE9097651270AF1C7FFB7C1548EF143DA10C94C61C7055926CE2B74788EE2`；SQLite 专项 `3B02694F5BA398BEBDAA2811603F1F8B74846436AE8954CBF00AAA47EE0682F8`；PostgreSQL 专项 `EE148597FFA8EE65CFFA248F23211ED7CC51F1178B01F9445E0827D619882FD9`。这些摘要不是整仓冻结版本。
