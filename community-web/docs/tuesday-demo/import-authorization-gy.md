# L184-GY：原型导入授权与原子性

## 范围

2026-12-01，Windows；独立 `ai_math_recommend/apps/api` 工作区，基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加未提交改动，不是 `community-web` 服务。读取现有金标准文件作为输入，数据库与账号均为独立合成测试数据；未修改金标准、真实研究库或活动 v6/v7，未部署本修复。

修复前，认证后撤销会话或管理员角色的导入仍返回 200；第二张卡写入失败后第一张卡已提交。现在批次在同一事务重核会话及管理员角色并追加快照，失败整批回滚。强制重导仅允许除版本号及更新时间外完全相同的内容，发现差异返回 409；不再覆盖不同原文、证据、审校或发布状态。此限制不是通用更新方案。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0 导入授权 | 认证后撤权不能继续导入 | 撤销会话返回 401，撤销角色返回 403；无卡及快照写入；锁定后并发撤权等待事务结束 | 临时 SQLite；PostgreSQL 17.12 独立合成库 | [SQLite 测试](../../../ai_math_recommend/tests/unit/test_import_authorization_l184.py)、[PostgreSQL 测试](../../../ai_math_recommend/tests/unit/test_api_postgresql.py) | 不涵盖外部身份提供商、直接数据库写者和其他写接口 |
| A0 导入原子性 | 批次失败、会话过期或内容冲突不留部分写入 | 第二卡注入异常前已刷新第一卡，最终两库均无卡；SQLite 提交前会话过期、忙锁及强制重导冲突均拒绝并回滚 | SQLite 9 项含迁移夹具通过；PostgreSQL 路由专项 1 项通过 | [导入实现](../../../ai_math_recommend/apps/api/app/routers/admin.py)、[SQLite 用例](../../../ai_math_recommend/tests/unit/test_import_authorization_l184.py)、[PostgreSQL 输出](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/9e5dfc5668b8a0085d2d5486e3b7ee0c/output.log) | PostgreSQL 会话中途到期、两管理员同时导入、真实负载及所有死锁排列未测 |
| A0 强制重导 | 保留原文、审校及发布门禁 | 内容不同时 409；已有审校及改动原文的合成用例未留下新版本；内容相同时按既有用例追加快照 | 临时 SQLite，相关组合 38 passed；新增专项及迁移夹具 9 passed | [测试](../../../ai_math_recommend/tests/unit/test_import_authorization_l184.py)、[设计记录](../../../ai_math_recommend/docs/adr/ADR-017-experimental-version-bound-review.md) | 真实数据更新需另行设计版本绑定和人工复核；已发布指针的强制导入专项尚待验证 |
| A0 原型回归及迁移 | 对受影响接口和原型套件回归 | 全量 343 passed、8 skipped、3 项弃用警告；Alembic SQLite 迁移专项 30 passed；金标准结构 30/30 | Windows，Python 3.13；原型专用虚拟环境，全量运行额外从系统包目录读取 YAML；隔离 PostgreSQL 专项单独执行 | [全量日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/cef8e466b09a64b24ae0513cd8a4c011/output.log)、[迁移测试](../../../ai_math_recommend/tests/unit/test_api_migrations.py) | 跳过项及真实旧库、正式迁移和部署不能由全量结果代替；混用系统 YAML 并非可复现的锁定环境 |
| 金标准结构 | 不改变现有金标准文件 | 只读结构校验 30/30 | Windows Python 3.13.1 | [校验脚本](../../../ai_math_recommend/scripts/validate_gold_set.py) | 不代表真实来源许可或逐题人工数学审核 |
| 私有演示 / 原方案 / 正式开放 | 分别判断完整验收 | 此修复未部署，不能证明两条活动演示写入链路或原方案全部完成；正式环境不能据此开放 | 仅测试客户端和合成数据库 | [现有演示验收表](acceptance.md)、[v6 角色检查](v6-roles-gx.md) | 真实身份、实体手机、完整升级与安全回退、种子卡审核及全路径仍待验 |

PostgreSQL 使用 `127.0.0.1:25440` 的 `cluster-gv-v1`、新建的 `aimath_l184_routes_gy_v1` 合成库；测试先检查空库、运行实验迁移，结束后集群已停止，数据库保留供审计。该回环 trust 集群不是生产配置。首次误用缺少 Alembic/psycopg 的系统 Python，专项被跳过；随后改用包含这些依赖的专用环境通过。

原型全量首次使用专用虚拟环境时因缺少 YAML 无法收集；系统 Python 重跑为 310 passed、6 skipped、1 failed，失败为缺少 Alembic。失败的 OIDC 用例在专用环境单独 1 passed。最终在专用环境补充系统 YAML 搜索路径后得到上述全量结果，不修改已安装依赖。

源码 SHA-256：`routers/admin.py` `BCAE95A657253C8BBD61AFBA1895843270277828221388372E24A1BEC3DCD106`，`cardjson.py` `064876D997ECFA38828FE57A8C9427B0B9B5DA0D1F336F0C9D318349B58F07FA`；SQLite 专项测试 `F288AB75FBFF8CA6AC831E13059D68B8A425F8AB49114E84EC5C36195C637A89`，PostgreSQL 测试 `A54B986AA0C67B555A9BDE41DF14790BEA40EC52E7DA5866607D3050618522D0`。这些摘要不是整仓冻结版本。

锁顺序是会话、按题号排序的既有卡、管理员角色，再检查会话，提交前再次检查。SQLite 是数据库级写保留锁；PostgreSQL 不锁不存在的卡，唯一约束及乐观版本冲突通过整批回滚处理。认证完成到持锁前的撤权先提交则拒绝；导入先持锁则同库撤权需等待。数据库所有者仍可绕过应用，不能据此声称不可绕过的授权或正式发布安全。
