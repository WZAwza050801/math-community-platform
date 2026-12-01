# A0 原型运行身份检查（L184-EE）

2026-11-30。独立 `ai_math_recommend` 合成原型；不涉及真实研究库、活动演示或编辑器。默认关闭的实验公开及发布路由在每次请求中增加运行身份检查。迁移器需要对象所有权，迁移校验不使用该运行身份限制。

路由检查 `session_user` 和 `current_user`，拒绝数据库、public schema、受保护历史表／函数的所有者或其成员；也拒绝超级用户、角色／数据库创建、复制、绕过行级安全、public schema 创建权及具有这些能力的成员关系。对所有成员关系采取保守策略，即使某项成员关系当前不能 SET ROLE 也拒绝。调用锁函数前后均检查；可信所有者仍能在检查之间修改对象，检查不是对抗所有者或超级用户的屏障。PostgreSQL 中角色属性不一定继承，但适用时可以切换角色，见[角色成员关系](https://www.postgresql.org/docs/17/role-membership.html)。

## 实测

- PostgreSQL 17.12、回环 25437、`cluster-v37`、新建合成数据库。真实只读 LOGIN 与 NOLOGIN 对象所有者分离；公开读取成功，内部审核表及私有字段不能读取。所有者身份直接访问和超级用户 `SET ROLE` 为只读身份均被拒绝。
- 改变只读角色的 SUPERUSER、CREATEROLE、CREATEDB、REPLICATION、BYPASSRLS、public schema CREATE、所有者成员资格，以及加入另一个有 CREATEROLE 的 NOINHERIT 成员角色后，接口均返回 503；撤销后恢复。测试还覆盖保护函数误授权、定义篡改及并发锁。最终 v9 **1 passed**；v8 另完成恢复及空库降级 **2 passed**。
- 合成写入账号与所有者分离，真实 API 完成导入、版本绑定审校、发布、搜索、抽卡、撤下及失权，触发器故障被拒；同一代码在 Chrome 158 无头的 1100px 和 390px 视口完成合成卡发布、阅读和撤下。最终两个专项 **2 passed**；不是真机或真实身份验收。
- 最终原型全量 **311 passed、8 skipped**，另有两条依赖弃用警告；实验 PostgreSQL 实例核实没有其他客户端后停止。
- 写入用例需要对部分历史表进行 `SELECT ... FOR UPDATE`，[PostgreSQL SELECT 文档](https://www.postgresql.org/docs/17/sql-select.html)要求至少一个字段的 UPDATE 权限。测试夹具授予较宽的表权限并依赖触发器拒绝历史更新，只用于确认流程，不是最小权限配置或生产授权模板。

正式运行角色的精确列权限、服务拆分、迁移所有者治理、连接池和故障恢复尚未设计或审计；历史函数和表的可信所有者仍可绕过。当前角色成员扫描在小规模合成实例完成，真实角色规模和性能未测。实验路由保持默认关闭，不批准用于真实数据或对外发布。[前一阶段只读与 ACL 恢复记录](readonly-guard-record.md)。
