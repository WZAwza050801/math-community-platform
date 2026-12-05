# L184-HH 快照后撤权与回退风险

2026-12-01。Windows、Python 3.12.13、v6 冻结代码、TestClient 与 pytest 新建的临时合成 SQLite。此实验未连接活动演示或真实库，也未使用、修改或部署旧版代码。原楼文本、标题及合成附件由夹具准备，跨主题引用与后续撤下走真实 API。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W7-撤楼后回退 | 快照后撤楼不得因恢复旧快照重新公开 | 测试先确认合成楼、跨主题引用、附件可读并在线备份；站务 API 撤楼后，新库 API/HTML 不显示正文，引用摘录为空且附件 404；恢复备份后上述内容重新可读。讨论仍公开，按标题搜索仍命中主题，这是预期而非已撤楼内容泄漏 | 两个临时数据库及其备份副本，v6 TestClient | [专项测试](rollback-revocation-hh-test.py) | 结果是风险复现，不是安全回退；未验证真实历史帖子、浏览器、旧代码或部署 |
| W7-撤主题后回退 | 快照后撤主题不得因恢复旧快照重新公开 | 站务 API 撤主题后最新库讨论和附件为 404、引用摘录为空、标题搜索不命中；恢复备份后正文、引用、附件及标题搜索结果全部重新出现 | 同上，独立测试库 | [专项测试](rollback-revocation-hh-test.py) | 必须阻止旧快照未经对账对外提供服务；在途请求、跨服务缓存与真实账号未验 |
| W7-恢复点对账 | 识别快照后授权变化和丢失的写入 | 实验中的主题状态、可见性、楼层状态和版本查询在两份库间不同；另一个快照后的合成回复不在恢复库中。恢复库完整性检查为 `ok`，但仍会重新暴露内容 | SQLite 在线备份，固定样本查询 | [专项测试](rollback-revocation-hh-test.py) | 该查询仅识别这一个样本，**不是通用对账器、停写机制或回退门禁**；还需覆盖角色、附件、回复解锁资格、引用、通知及其他库，任何差异都不能自动合并 |
| W7-相关回归 | 实验与现有站务撤下测试共同通过 | 新增 2 项单独通过；与 v6 冻结版 `tests/test_moderation_withdrawal.py` 组合 **18 passed / 1 warning** | 同上，冻结环境 `.venv`，pytest 禁用缓存 | [站务测试](../../../_scratch/l184-web-frozen-v6/community-web/tests/test_moderation_withdrawal.py)、[专项测试](rollback-revocation-hh-test.py) | 一条现有 Starlette/httpx 弃用警告；未覆盖完整 W7，也不批准正式回退 |

关键结论：**数据库完整、能启动、能读取，并不代表回退后权限仍正确。** 对真实回退应先停止并核实所有写入、保存独立一致备份、核对快照后撤权和其他变更，完成经验证的隔离与冲突处理；当前尚未形成可对外使用的无损回退方案。不得直接把旧版连接升级后的库，也不得未经对账公开旧快照。现有 `ops/staging/README.md` 的冲突指引属于 L171 车道，本次未修改。

复测命令（在 `_scratch/l184-web-frozen-v6/community-web`，设置 `PYTHONDONTWRITEBYTECODE=1` 和 `PYTHONPATH` 为该目录）：

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_moderation_withdrawal.py "D:\数学研究平台开发\community-web\docs\tuesday-demo\rollback-revocation-hh-test.py"
```

SHA-256：测试 `6ECC3068974E27D84F89431445B0A885B32E6AFE64C6E9358045218FBDF556FE`；冻结 `writes.py` `B3499F48F8537F56F58AD88087F6F244E2C642ED7DF0ADAF3F92B61A79A75A36`，`read_api.py` `7474981B7DDD68095402F60C522B21063F264F03ED02E3BCD648A55D12C78820`，`db.py` `D97A5F5E92422057166AA81D61C2033AA4B3CF95036D24BFDE34183452A60DFD`，冻结站务测试 `CC833A3963E84EC952AA7B769DC0FEDBB6BE838DACA8BE391859A3519A804B3B`。这些不是整份快照或活动进程的摘要。
