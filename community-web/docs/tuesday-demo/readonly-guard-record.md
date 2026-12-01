# A0 原型只读身份与历史保护实验（L184-ED）

2026-11-30，范围是独立的 `ai_math_recommend` 原型，功能默认关闭；没有修改活动演示、研究源库或编辑器。这是合成数据库实验，不代表私有演示或正式发布通过。

`0011_public_append_only` 的请求保护需要对四张历史表持有 PostgreSQL `ROW EXCLUSIVE NOWAIT` 锁，普通只读账号不能自行取得。`0012_guard_lock_helper` 新增无参数、固定表名的安全定义者函数，在迁移事务中撤销默认 PUBLIC 执行权；应用在调用前检查函数和授权，调用后持锁检查触发器并再次检查函数。函数只提供锁能力，不因取得锁而允许读取或修改审核记录。

## 独立实例与结果

- PostgreSQL 17.12，`127.0.0.1:25437`，`cluster-v37`，全新合成库和测试角色；代码为未提交工作区。
- [概念验证脚本](readonly-guard-poc.py)和[结果](readonly-guard-poc-v1.json)：独立登录角色没有审核表读取、写入和维护权限，取得固定锁；并发停用触发器被阻止，其他账号无法调用函数。
- [只读身份端到端测试](../../../ai_math_recommend/tests/unit/test_guard_readonly.py)：真实 LOGIN 只读角色与 NOLOGIN 所有者分离；公开列表、抽卡和详情可用，私有字段和审核表直接读取被拒；额外验证临时对象遮蔽、DDL 竞争、缺少执行权、PUBLIC 执行权、转授权、错误搜索路径、错误所有者及伪造函数。伪造函数含序列副作用，验证 503 出现在函数执行之前。
- 同一测试对合成库做 `pg_dump` / `pg_restore`：保留 ACL 的恢复库由原只读角色访问成功；`--no-acl` 重新出现 PUBLIC EXECUTE，保护检查拒绝。空库降级在存在额外执行授权时拒绝，撤销后可降级和重新升级。v6 最终 **2 passed**。
- 已有 PostgreSQL 发布接口、迁移和备份专项在同实例新建合成库 **3 passed**；SQLite/API 相关专项 **36 passed、1 skipped**。原型全量 **311 passed、8 skipped**（含两条既有弃用警告）；金标准结构检查 **30/30**。独立实例确认无其他客户端后已停止。

## 适用边界

本阶段迁移不负责创建或分配真实角色；当时尚未强制运行账号不是所有者。后续 L184-EE 增加了实验路由的运行身份检查，见 [身份隔离](role-isolation-record.md)。所有者或超级用户能够替换函数，并可能在检查之间更改数据库对象。实际使用必须另行设计并核验对象权限、可信迁移和连接生命周期；锁一直保持至事务结束，持有连接不结束可影响其他操作。普通 API 的其他授权、可信登录、真实数据和正式恢复方案均未由本测试解决。

备份测试仅在同一集群中使用既有合成角色，跨集群角色映射、权限复原和旧库恢复没有验证。实验接口保持关闭，不批准将实验迁移应用于真实库或对外发布。此前 [0011 请求保护记录](public-guard-record.md)中的纯 SELECT 无法直接锁表结论仍适用于直接执行锁的旧版本，0012 的受限函数是新的实验路径。

参考：[PostgreSQL CREATE FUNCTION 安全定义者注意事项](https://www.postgresql.org/docs/17/sql-createfunction.html)、[PostgreSQL LOCK](https://www.postgresql.org/docs/17/sql-lock.html)。
