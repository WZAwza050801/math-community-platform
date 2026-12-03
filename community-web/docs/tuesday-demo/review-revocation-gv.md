# L184-GV：原型审校撤权并发回执

## 范围

2026-12-01，Windows，`ai_math_recommend` 基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加本轮未提交改动，Python 3.13.1。此项位于独立的 `ai_math_recommend/apps/api`，不是 `community-web`。不修改研究库、金标准卡、运行中的 v6/v7 或移动端；未部署。

认证从合成服务端会话和角色获取，审校绑定现有版本快照。认证后撤销会话或角色，旧代码实测仍返回 200 并写入；新代码在审校事务中重核会话、卡片及角色并持锁至提交。SQLite 使用 `BEGIN IMMEDIATE`；PostgreSQL 使用行锁。会话在等待期间过期也被拒绝。持锁后再撤权的请求等待事务完成，先提交的撤权使审校拒绝。异常时不写版本或绑定。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0/A1 审校撤权 | 认证后撤销会话或角色不能继续写审校 | 修复前合成会话撤销后返回 200；修复后分别返回 401、403，版本及绑定不变 | SQLite 临时合成库；PostgreSQL 17.12 隔离库 | [SQLite 专项](../../../ai_math_recommend/tests/unit/test_review_revocation_l184.py)；[PostgreSQL 专项](../../../ai_math_recommend/tests/unit/test_api_postgresql.py) | 非全站授权；其他内部写接口和真实身份待验 |
| A0/A1 并发顺序 | 会话、角色撤销与审校写入可序列化 | 审校持锁时两种撤销写入被阻止；锁释放后会话可撤销；SQLite 等锁失败返回 503，过期返回 401，不写审校 | 临时 SQLite 和 PostgreSQL 合成库；相关 SQLite 组合 38 passed；PostgreSQL 四项 4 passed | [审校入口](../../../ai_math_recommend/apps/api/app/routers/reviews.py)；[授权检查](../../../ai_math_recommend/apps/api/app/authorization.py) | SQLite 整库写锁和超时重试的生产负载待测；非应用数据库写者及外部身份撤权不在测试范围 |
| A0 Alembic / PostgreSQL | 原型实验迁移、发布与恢复回归不退化 | 独立 PostgreSQL 四项通过，含空库迁移、旧库拒绝、合成备份恢复和实验发布 | PostgreSQL 17.12，`cluster-gv-v1`，`127.0.0.1:25440`，五个全新 `_gv_v2` 合成库；测试后已关闭 | [PostgreSQL 集成测试](../../../ai_math_recommend/tests/unit/test_api_postgresql.py)；本机 `D:/l184-postgresql-isolated-v1/cluster-gv-v1.log` | 不代表真实旧库迁移、正式恢复或校园 OIDC 通过 |
| A0/A1 原型回归 | 最新原型全部回归，区分可选测试 | 335 passed、8 skipped、2 项弃用警告；审校两份源码和三份测试运行前后 SHA-256 相同；另有 requests 依赖版本告警 | Windows，Python 3.13.1，独立原型测试环境；PostgreSQL 四项另行运行 | [本机测试输出](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/9466faa268df33505d3ffd1c1829a0a0/output.log) | 散列只覆盖所列五个文件，不是全仓冻结；跳过项和真实环境仍需分别验收 |
| 原型金标准 | 保持既有金标准结构 | 30/30 结构检查通过；未修改题卡 | Python 3.13.1；本机只读金标准 | [校验脚本](../../../ai_math_recommend/scripts/validate_gold_set.py) | 不是逐卡人工数学或来源许可批准 |
| 私有演示 / W7 | 将通过的修改部署并完成两条真实使用路径 | 本项未部署；2026-12-01 本机只读检查发现 v6 站点、原型及数据库端口均未监听，站点健康检查连接失败；未启动或更改演示，也未改变暂停的 v7 | 本轮仅合成数据库及测试客户端；v6 回环端口 18969、18970、25439 | [演示入口及启动顺序](README.md)；[原型限制](../../../ai_math_recommend/docs/adr/ADR-017-experimental-version-bound-review.md) | 重启前核对独立实例与数据、端口和证书；两条路径最终验收、真实设备、完整升级和安全回退仍待完成 |

代码 SHA-256：`authorization.py` `CF4079F91AFA1077E610F703570A73AB0E703C003B040BE1FADE947117BE9519`；`routers/reviews.py` `249E7AD5EF5F08F5BDFA4C6AC9C8EC1D15EDB87448DF183EEA44F52025F99111`；业务测试 `BC7FFE2D42789B3A6B16E9326E5812E10CE655187EBEBB7CB778A13D8BD9CCB4`；SQLite 测试 `9805D4F804A10D767DF78F50DB5F3A259F47D322C5D0BE2333192A040CD1FE41`；PostgreSQL 测试 `2A89D3A2AE648E67B9307106D405237ED36AB56D01B5B62A4CB330DD529A00C2`。

PostgreSQL 集群采用本机回环 trust 身份，只供合成测试，不能用于生产。测试只覆盖同库会话及角色撤销；未保证外部身份提供商即时撤权、其他写接口或已发出的响应。本轮不认定私有演示全项跑通、原方案全通过或正式环境可开放。
