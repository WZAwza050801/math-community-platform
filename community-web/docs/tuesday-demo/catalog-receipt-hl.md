# L184-HL：已批准问题投稿回执恢复

2026-12-01。`community-web` 工作区代码，基础提交 `6dd3ff6adef16a77507684af30e9962e20b1c42e` 加未提交改动；未部署活动 v6 或 v7，不修改真实问题或审校数据。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| A2 投稿回执 | 同账号同请求成功后，发布快照撤下、变化或服务不可用时可确认已提交，不恢复已取消的关联 | 修复前分别返回 409、409、503；修复后合成上游撤下、同版本投影变化、响应格式异常及关闭监听后的同请求均返回 303。已取消关联仍为 inactive；新意图仍核验上游，失败不产生新主题 | Windows，Python 3.12.13，FastAPI 0.165.0，Starlette 1.10.0，httpx 0.28.1，pytest 9.2.0；临时合成 SQLite、回环 TLS 和 TestClient；最终专项 7 passed / 1 warning | [测试](../../tests/test_catalog_receipt_hl.py)、[修复前日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/ed29b6fe326f73f0747548f536d45675/output.log)、[专项日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/1091b1364d72ca231d239cc819996370/output.log) | 仅服务端合成测试；尚未部署或验证活动演示和真实网络。格式异常与关闭监听分别测量，不代表全部超时及网络故障 |
| A2 权限与幂等 | 回执按当前账号、会话、CSRF、请求内容与实验服务命名空间隔离 | 错误 CSRF 403、过期或已删除会话 401；另一账号不能取得原回执；带内部问题编号时审校角色撤销后 422；实验保护关闭、开关停用或证书命名空间变化后拒绝；改正文或有效摘要返回冲突，无效摘要 422 | 同上，注销通过直接删除合成会话和标记 closed 模拟，证书更换为重新创建应用 | [专项测试](../../tests/test_catalog_receipt_hl.py)、[角色规则](../../site_app/research_access_l184.py) | 并未执行完整注销流程或真实 OIDC；证书轮换后旧回执不能恢复，CA 文件散列不是正式的服务身份；对象级授权及在途权限变化仍待验 |
| A2 并发和附件 | 同请求重复提交不重复写，已消费附件的重试不重新绑定 | 两个独立 TestClient 在上游核验完成后以屏障同时继续，均返回 303，只有一个主题和关联；真实暂存合成 TEX 提交后被消费，撤下上游后的重试保留单一附件 | 同上；屏障只制造一种执行时序，不是数据库锁等待证明 | [专项测试](../../tests/test_catalog_receipt_hl.py) | 上游核验和站点事务并非跨服务原子；首次请求尚未留下回执时另一个请求可能先遇到上游失败；更多并发时序、不同格式和浏览器重试待验 |
| A2 相关回归 | 公开目录、关联、投稿、角色与幂等行为保持 | 组合 66 passed / 1 warning，包含附件用例加入前的 6 项 HL；随后完整 HL 专项 7 passed | 相同工作区及测试环境；组合含既有浏览器专项 | [组合日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/2a73584a2c3a0cb65a61d06fefcf560f/output.log)、[专项日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/1091b1364d72ca231d239cc819996370/output.log) | 非全站最终回归；浏览器测试的内容和宽度以对应既有测试为准，未验证实体设备 |
| 私有演示 / 原方案 / 正式开放 | 分别判断 | 本次仅修复工作区绑定投稿回执，不足以判定两条完整演示路径、原方案或正式开放通过 | 隔离合成环境 | [统一验收表](acceptance.md)、[既有 v6 路径](demo-two-path-record.md) | 完整混排及治理、真实种子人审、真实身份、真机和安全回退等仍须分别完成 |

回放前检查实验配置、当前会话、CSRF、内部候选角色以及按账号、意图、内容和发布快照命名空间绑定的摘要；没有回执才访问上游并走原事务。错误和冲突不会重建关联。测试的注销状态为模拟，非注销端到端证明。

源码 SHA-256：`writes.py` `1FC47E005EC778C4298B1ECE1D297B0E3C31C28BE9BB00EE072429D0BD08923C`；`public_catalog_l184.py` `A696EA077ACDAA0509D15E1EF2467B39C131AF28995712EF6246AE43FD11ED06`；测试 `2522C17E00C31B690C501A5E4AEE897BF2D03934F98AA250E797CE4E9BD32C94`。摘要不代表整仓冻结；警告为 Starlette TestClient 对 httpx 的弃用提示。旧代码可能恢复回执无法确认的问题，尚未证明安全回退。
