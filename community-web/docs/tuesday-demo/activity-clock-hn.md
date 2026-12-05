# L184-HN：动态时间与演示榜单

2026-12-01。只修改 `community-web` 工作区，测试使用新建临时合成 SQLite 和 TestClient；未部署到活动 v6/v7，未修改真实数据、编辑器、移动端、L188 或 L171 运维目录。工作区含此前 HL 的未提交投稿回执修改。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W4-05-动态 | 实际公开活动推进收藏动态，待审和重复审核不推进 | 修复前模拟 11-25 的批准仍写为固定 11-24；修改后主题批准和回复批准分别显示受控写入时间，待审和同一审核请求重放不改时间；两主题用例中公开回复令对应收藏动态上移；另直接核对 `_activity_stamp` 在本机系统时钟前后范围内 | Windows、Python 3.12.13，FastAPI 0.165.0、Starlette 1.10.0、httpx 0.28.1、pytest 9.2.0；临时 SQLite、TestClient；除系统时钟专项外使用受控写入时间，榜单当前时间使用替身 | [测试](../../tests/test_activity_clock_hn.py)、[修复前日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/0da74aa0478c4c5f75130c5c84ad75ad/output.log) | 旧记录的冻结时间不能自动推断或修复；同一秒内的活动时间可能相同；未验证浏览器、真机或活动演示 |
| W6-03-榜单 | 保留演示固定统计时点，正常库与未来时间不受不合理映射 | 有 `meta.stats_as_of` 时，仅排名投影将已发生、晚于固定时点的活动映射到该时点；输出和存储仍为实际时间，超出当前系统时间的记录不映射。无固定时点时沿用原排名算法 | 同上，榜单当前时间使用测试替身；原榜单既有测试另跑 | [测试](../../tests/test_activity_clock_hn.py)、[排名实现](../../site_app/read_api.py) | 该逻辑依赖 `meta.stats_as_of` 的存在，不能仅凭此断定数据一定是演示库；这是包含当前互动计数的演示榜单，不是历史快照。本机时钟错误、跨时区非标准旧数据及真实论坛导入仍待验 |
| W6-回复撤回 | 最后公开活动来自待审回复的审核时，撤下和恢复后使用可见楼层时间 | 两条回复的创建和批准时间分别不同；修复前撤下第二条后收藏动态仍为其审核时间，修复后回到第一条的审核时间，恢复后恢复第二条审核时间；回复计数不一致时置空而不猜测 | 同上，站务 API 与合成账号 | [失败日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/8c64c0017b206e443d6e034de317c171/output.log)、[测试](../../tests/test_activity_clock_hn.py) | 依赖可核对的审核日志；历史缺失或不一致记录、其他活动来源、并发时钟倒退及跨服务缓存需另验；不代表安全回退 |

最终专项 **5 passed / 1 warning**（18.70 秒），[原始日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/e96f4ffc3626a45a97c693e87030c67a/output.log)。最终动态、关注、阅读、榜单、主题、撤下、通知及回复可见组合 **109 passed / 1 warning**（193.40 秒），[原始日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/54104be6c91fff442f852d9d6435fb94/output.log)。因同一时钟还用于公告，另跑公告专项 **7 passed / 1 warning**（10.79 秒），[原始日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/f2b5638abe836229eb59225a7ec70d43/output.log)；该专项覆盖公告发布、时间边界、撤下和权限，不单独验证公告 `published_at` 的实际值。警告均为现有 Starlette TestClient/httpx 弃用提示。

固定统计时点并不等于停止站点写入；安全回退仍须停写、保存一致副本和处理快照后权限及写入，尚未通过。这些测试不是全站回归。

命令：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_activity_clock_hn.py
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_activity_clock_hn.py tests/test_following_feed.py tests/test_read_path.py tests/test_hot_periods.py tests/test_topic_placement.py tests/test_moderation_withdrawal.py tests/test_publication_notifications.py tests/test_reply_visible.py
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_site_notices.py
```

SHA-256：`writes.py` `760EBA98554AB2240326456D1D736386AA40BEB89DA446D0186F9CB8E9F79C92`；`read_api.py` `D75A5CE504DF51030B0776EAF978402B940CBA1214D989B6374492FDCEE3183C`；测试 `D89960782640AF7E4990FB664B80F6A5687413D4456CC875113EEABD4EC31ED1`。这些摘要不代表完整代码冻结或活动进程版本。
