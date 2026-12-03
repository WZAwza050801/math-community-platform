# L184-HK：原型 PostgreSQL 生命周期并发

2026-12-01。针对独立 `ai_math_recommend/apps/api` 的 A0 生命周期，依据领域模型 §3.4、ADR-012 和 ADR-017，补充 HC 未覆盖的 PostgreSQL 同版本重叠请求证据。基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加未提交工作区改动；并非 `community-web`，未部署到活动 v6 或 v7。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0 生命周期并发 | 两个同版本操作真正重叠时，至多一次迁移和一次新快照，操作者来自服务端 | 两个独立合成管理员及会话发起同版请求。测试在首请求已持锁、暂存前暂停，数据库 `pg_stat_activity` 和 `pg_blocking_pids` 观察到第二请求的卡表 `FOR UPDATE` 等待首事务；释放后首请求 200、第二请求 409，最终版本 2、快照仅 1 和 2、当前 JSON 与版本 2 一致，变更人是首请求会话身份而非伪造字段 | Windows，PostgreSQL 17.12，Alembic 新库迁移，FastAPI TestClient，Python 3.13.1，隔离合成数据；专项 1 passed / 1 warning | [测试代码](../../../ai_math_recommend/tests/unit/test_lifecycle_postgresql_hk.py)、[专项日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/0a1cca485e9f89d9ba3e7b98e98ddaf8/output.log)、[HC 原回执](lifecycle-version-hc.md) | 只覆盖一种持锁顺序与该接口，不证明任意写接口、真实身份服务撤权、绕过应用的数据库写者或生产部署；客户端声明版本不证明实际阅读 |
| A0 原有门禁与相关回归 | 状态机及直接发布禁令保持 | 并发后直接迁移 published 返回 400，非法返回 candidate 为 409；SQLite 生命周期版本和撤权组合 18 passed、PostgreSQL 专项按未配置跳过 1 项，1 warning；金标准结构 30/30 | 同原型 Python 环境；SQLite 临时库和结构校验 | [SQLite 回归日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/6a03e9e0cc9632a9ae21c1c16bffefe3/output.log)、[结构校验日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/380ac9236ee8a60f37a3a24f0ae35c28/output.log) | 未重跑原型全量；结构校验不是来源许可、人工数学审核或发布批准。警告为 Starlette 测试客户端依赖弃用提示 |
| 私有演示 / 原方案 / 正式开放 | 三者分别判断 | 本次只验证原型接口并发，未重新演示两条完整路径，不能据此认定私有演示、原方案或正式开放通过 | 隔离测试，不改变运行站点 | [统一验收表](acceptance.md) | 两路径混排及完整治理、真实 OIDC、真机、真实种子人审和安全回退仍需分别完成 |

测试使用 `127.0.0.1:25440`、`D:/l184-postgresql-isolated-v1/cluster-gv-v1` 和新建 `aimath_l184_lifecycle_hk_v1`，先校验端口、集群名、路径、库名与空库，再运行实验迁移；实例已停止，合成库保留。数据库连接是隔离集群所有者且使用回环 trust，不代表生产最小权限。测试卡由既有金标准夹具派生到合成库，不修改源文件，也不是人工审核证明。

测试输入为两个带不同服务端会话的 `expected_version: 1` 请求；输出为锁等待观测、响应和数据库快照断言。测试对第一笔事务注入等待，仅用于制造可观察的竞争，不改变应用实现。出现问题应停用写入口并核对版本历史和权限；回退旧代码可能恢复陈旧写入风险，未验证为安全回退。

源码 SHA-256：测试 `30D0DC32CCCA5A287BA4C41286ABDCFDD60FCE842AF1DF01D4C5AF1F45665C53`；`lifecycle.py` `B7D2A3CFE776D5885C6F40D327E5AD66043E66386ECD7F98F3ED00C071F7B4C3`。摘要不代表整仓冻结。该环境不声称锁文件恢复；既有活跃演示未重启，25439、18970、18969 复核仍监听，25440 未监听。
