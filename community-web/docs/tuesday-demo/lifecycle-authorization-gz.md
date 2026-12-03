# L184-GZ：原型生命周期授权

## 范围

2026-12-01，Windows。独立 `ai_math_recommend/apps/api` 工作区，基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加未提交改动；不是 `community-web` 服务。仅用临时 SQLite 和独立 PostgreSQL 合成身份与隔离数据库，测试卡由金标准卡复制并改为测试题号和候选状态；不修改金标准、真实研究库或活动 v6/v7。

修复前，认证后撤销管理员会话或角色仍可迁移，且调用方可以伪造历史快照的 `changed_by`。改动后同事务持有会话、卡和管理员角色锁，基于锁后的当前状态执行状态机并追加快照，提交前再次检查会话；旧请求字段仍可接受，但变更人来自服务端会话。异常回滚，不通过 lifecycle 直接发布，有公开指针的已发布卡仍需先撤下。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0 生命周期权限 | 认证后撤权不能继续写入 | 撤销会话后 401、撤销管理员角色后 403，卡片及版本保持不变；写入先持锁时并发撤权被阻塞 | 临时 SQLite 与 PostgreSQL 17.12 新建合成库；SQLite 相关组合 47 passed；PostgreSQL 路由专项 1 passed | [SQLite 用例](../../../ai_math_recommend/tests/unit/test_lifecycle_revocation_l184.py)、[PostgreSQL 用例](../../../ai_math_recommend/tests/unit/test_api_postgresql.py)、[PostgreSQL 日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/230f5a26f115c01b28b1b59a0a839934/output.log) | 真实 OIDC、跨库撤权、直接数据库写者和部署未验证 |
| A0 版本及门禁 | 状态和快照同事务写入，不绕过发布 | SQLite 模拟提交前到期，已刷新卡片及快照均回滚；忙锁返回 503；PostgreSQL 已有公开指针时迁移 409、公开内容不变；状态机正常与非法迁移测试通过 | 同上 | [实现](../../../ai_math_recommend/apps/api/app/routers/lifecycle.py)、[业务测试](../../../ai_math_recommend/tests/unit/test_api.py) | PostgreSQL 到期、全排列并发和数据库故障未全面测试；请求没有所见版本字段，不能证明操作人看到的是当前稿 |
| A0 操作者归属 | 历史版本不能使用客户端伪造的变更人 | SQLite 与 PostgreSQL 均检查伪造 `changed_by` 被忽略，版本记录为服务端会话派生身份 | 同上 | [SQLite 用例](../../../ai_math_recommend/tests/unit/test_lifecycle_revocation_l184.py)、[PostgreSQL 用例](../../../ai_math_recommend/tests/unit/test_api_postgresql.py) | 身份散列不是数字签名；真实身份归属及历史数据待单独审查 |
| A0 发布边界回归 | 缺失公开指针表时拒绝迁移 | 修正只伪造身份的旧夹具，改用真正的隔离合成会话和管理员角色；缺表返回 503、状态不变。发布门禁及生命周期组合 20 passed；迁移专项 30 passed | 临时 SQLite，Python 3.13 | [发布路由用例](../../../ai_math_recommend/tests/unit/test_publication_routes.py)、[迁移用例](../../../ai_math_recommend/tests/unit/test_api_migrations.py) | 不能代替真实旧库与正式迁移验证 |
| A0 原型回归 | 按当前工作区代码执行完整测试 | 350 passed、8 skipped、3 项弃用警告 | Windows，Python 3.13，专用虚拟环境补充系统 YAML 搜索路径；PostgreSQL 专项单独运行 | [全量日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/be684379883dda529132f9e6af034b78/output.log) | 未固定整个工作树，混用系统 YAML 不是锁定环境；跳过项、正式部署和真实数据需单独验证 |
| 金标准 | 保持真实数据不变 | 只读结构校验 30/30；原型契约和金标准测试 19 passed | Windows Python 3.13.1，专用环境附加系统 YAML 路径 | [校验脚本](../../../ai_math_recommend/scripts/validate_gold_set.py)、[契约测试](../../../ai_math_recommend/tests/contract) | 不能替代来源许可或数学人工审核 |
| 私有演示 / 原方案 / 正式开放 | 分别判断验收 | 修复未部署，不能证明活动演示的两条写入路径；不能据此宣称原方案全部通过或正式开放 | 仅测试客户端与隔离库 | [现有验收表](acceptance.md) | 创建卡及其他写接口的在途撤权、真实设备、完整回退、人工审核等仍待验 |

PostgreSQL 测试使用回环 `127.0.0.1:25440`、`cluster-gv-v1` 中新建的 `aimath_l184_routes_gz_v1`，先核对空库，再运行实验迁移；测试结束后集群已停止，数据库保留供审计。此 trust 测试配置不是生产配置。SQLite 使用数据库级写保留锁，PostgreSQL 行锁按会话、卡、角色顺序取得；依赖同库撤权遵循这些锁，不承诺对外部身份服务或数据库所有者生效。

首次全量为 348 passed、8 skipped、1 failed：旧的公开指针缺表测试仅伪造 `Principal`，新事务检查因缺少服务端会话返回 401，尚未进入缺表检查。补充合成会话及角色后，该项和相关组合已通过。因运行期间更新了 OpenAPI 字段说明和相应测试，中止了尚未完成的一次回归；最终文件版本重跑 350 passed、8 skipped。授权与 OpenAPI 专项 11 passed。

源码 SHA-256：`routers/lifecycle.py` `33B882F59114A7EE9AA6A7A41DCFAEB5C72CCE383EB0C8DE657F9364348BEE62`；`schemas.py` `66CAA7D82793351FB4F208FA6E983BA0BC9A239134B7B41116512D235F63E1E4`；SQLite 专项 `9AEDE5B81144C61FCFB851B0684DB18EAD3DEAF7BE8F458AD725901B5559E4D9`；PostgreSQL 测试 `40648CF815255279E5BA724B5B2D40703FC5FCF9B2FA6B91A56D35478A459CAA`；发布路由测试 `2127A742105E998FE3C577E0B3C30B69F984DC5BDE41E6B0F5712F450CAE3DCA`。这不是整仓冻结版本。
