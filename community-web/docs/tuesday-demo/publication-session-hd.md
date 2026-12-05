# L184-HD 实验发布及撤下会话复核

2026-12-01。`ai_math_recommend/apps/api` 独立原型，基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加未提交工作区变更；不等同 `community-web` 或当前运行的 v6。对应领域模型 §3.4、ADR-012 和 ADR-017；实验路由继续默认关闭。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0 发布会话 | 已认证管理员的会话在写入期间到期时，提交前复核并回滚 | 发布暂存卡版本、修订和指针后，测试中模拟到期；返回 401、`no-store`，原卡版本仍为 3、无第 4 版快照、无公开修订和指针；恢复时钟后正常发布成功 | Windows、PostgreSQL 17.12、隔离新库、TestClient、合成会话及角色 | [PostgreSQL 路由测试](../../../ai_math_recommend/tests/unit/test_api_postgresql.py)、[日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/0f81ff3e40af806df24be9593fc69c07/output.log) | 尚未部署；模拟的是应用检查时钟，不是真实身份服务；检查瞬间到提交之间仍可能跨越到期时刻 |
| A0 撤下会话 | 同样的到期场景不得留下撤下审计或移除指针 | 撤下暂存后模拟到期返回 401、`no-store`；原指针和公开投影保留，未新增撤下审计；恢复时钟后正常撤下成功 | 同上；路由专项共 1 passed / 1 warning | 同上、[实现](../../../ai_math_recommend/apps/api/app/routers/publication.py) | 其他写路径、真实 OIDC、对象权限及跨服务缓存仍须单列；直接调用底层服务不自动检查会话 |
| A0 回归 | 未弱化版本、角色和发布门禁 | 原型全量 370 passed / 9 skipped / 2 warnings；金标准结构 30/30；PostgreSQL 路由专项另计 1 passed | Python 3.13 原型虚拟环境额外使用系统 `site-packages`；PostgreSQL 为新建隔离库 | [全量日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/11ca07714f85b4be8dec8c5d869c05af/output.log)、[金标准校验器](../../../ai_math_recommend/scripts/validate_gold_set.py) | 混合依赖不是锁定环境；结构合格不证明来源许可或数学审核。全量中数据库专项跳过，独立结果不可直接加总为全量 |

测试在先校验实例名称、目录、空库和端口之后使用 `cluster-gv-v1` 的新库 `aimath_l184_routes_hd_v1`。测试导入金标准数据到该合成库，另将测试卡的可见性、审批与操作标为合成；不更改真实金标准源文件，不能作为人工审核或公开许可。数据库所有者和写入测试角色不代表生产最小权限配置。测试结束已停止集群，保留合成数据库用于复核。

本次无数据模型、迁移或外部依赖变更，也未更改发布门禁。检查保持已获取的会话行锁和角色锁至事务结束，但不能阻止数据库所有者或外部身份提供商绕开该事务。出现问题应停用实验路由并核对事务；直接退回旧实现会重新引入到期窗口，不是已验证的安全回退。

SHA-256：`publication.py` `991158C49B8BC7EABE704E3E4B61F0D88FE1784B800CC4E6BF0ADDC3EAEFAA22`；PostgreSQL 测试 `8D0036038FE12F7306399B17B300B972EBA39E963AB8FC2722C43CEC25E71EE9`。这些摘要不代表完整仓库或活动进程。
