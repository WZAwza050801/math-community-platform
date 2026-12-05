# L184-HC：原型生命周期所见版本

2026-12-01，独立 `ai_math_recommend/apps/api` 工作区，基础提交 `83d9c709703d33733e1df49676e47ea1e8a644a3` 加未提交改动；不是 `community-web`，未部署 v6/v7。对应 `docs/02_DOMAIN_MODEL_AND_SCHEMA.md` §3.4 和 ADR-012/017；仅隔离合成身份与数据。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A0 生命周期版本 | 请求声明所见版本；版本变化或快照异常不得迁移 | 缺失、零、负数、布尔、字符串及浮点版本返回 422；认证后、锁前有审校写入时旧版本返回 409，重新读取并确认版本后可提交；快照缺失或不一致返回 409 | 临时 SQLite、合成身份、TestClient | [专项测试](../../../ai_math_recommend/tests/unit/test_lifecycle_version_l184.py)、[实现](../../../ai_math_recommend/apps/api/app/routers/lifecycle.py) | 版本号是客户端声明，不证明操作者实际阅读；旧库历史可能缺快照，需先对账，不能自动补造可信历史 |
| A0 并发与原有门禁 | 同版本不能产生两次迁移；保留撤权与发布约束 | SQLite 两并发请求一项 200、一项 409；撤权、事务回滚、直接发布禁令及缺失指针表的拒绝保留。合成 PostgreSQL 验证旧版本拒绝、卡锁和存在公开指针时的具体拒绝理由 | SQLite 相关组合 50 passed；PostgreSQL 17.12 新建合成库路由专项 1 passed | [授权回归](../../../ai_math_recommend/tests/unit/test_lifecycle_revocation_l184.py)、[PostgreSQL 路由测试](../../../ai_math_recommend/tests/unit/test_api_postgresql.py) | PostgreSQL 同版本并发、真实身份服务撤权及绕过应用的数据库写者未覆盖；不能外推其他写接口 |
| A0 API 兼容 | 旧客户端不能默默对新版本操作 | `{target}` 旧请求现在返回 422；调用方需带上读到的 `audit.current_version`，409 后重新读取并由操作者确认，不能自动换成最新版本重试 | 原型未提交工作区，OpenAPI 和 TestClient | [API 说明](../../../ai_math_recommend/apps/api/README.md)、[ADR](../../../ai_math_recommend/docs/adr/ADR-017-experimental-version-bound-review.md) | 这是破坏性接口收紧；外部调用方清单、UI 提示、实际部署与升级回退尚未验证 |
| A0 回归 | 原型测试及金标准结构保持 | 全量 370 passed / 9 skipped，金标准结构 30/30 | Windows Python 3.13、隔离 SQLite；原型虚拟环境额外设置系统 Python `site-packages` 路径 | [全量日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/a0015143a21d1b32d1a673630361ed0f/output.log)、[金标准校验](../../../ai_math_recommend/scripts/validate_gold_set.py) | 混合依赖不是锁定环境；全量跳过的 PostgreSQL 专项另行运行，结构校验不证明许可或人工数学审核 |
| 私有演示 / 原方案 / 正式开放 | 分别判断 | 修复未部署；两条活动演示全路径未完成，不能认定原方案全部通过或正式开放 | 隔离测试 | [统一验收表](acceptance.md) | 真实身份、真机、种子审核、完整安全回退等仍待验 |

PostgreSQL 测试连接回环 `127.0.0.1:25440`、`cluster-gv-v1` 中新建的 `aimath_l184_routes_hc_v1`，先检查实例标识与空库再执行实验迁移，测试后集群停止、数据库保留；合成测试角色不等同生产最小权限。首次启动未设置 `cluster_name`，身份检查拒绝继续且未创建库；核对后显式设置名称并重新运行。SQLite 首次测试收集因新增测试导入顺序报错，调整后重跑通过。

此变更不增加数据库字段或迁移，不改真实金标准、来源或审校历史；状态机和发布门禁不弱化。若升级出现问题，应先停用该写入口、保留数据并核对客户端及版本历史；直接退回接受无版本请求的旧代码会重新引入陈旧操作风险，不应当作已验证安全回退。

源码 SHA-256：`lifecycle.py` `B7D2A3CFE776D5885C6F40D327E5AD66043E66386ECD7F98F3ED00C071F7B4C3`；`schemas.py` `2FD3E003DAE1AF3D25026F733A967DECAB92B3DC36F41331AF68537794133331`；SQLite 专项 `FFE42BC8B9AF587FFEF128034ECC1A3A11D5808C2AD2FC733010769D06E8BCD4`；PostgreSQL 测试 `5558609AB8C3401412392343211574BC63C6C9F96FB3EA49E7D8DFE7BFF28BE7`。这些摘要不代表整仓冻结。
