# L184-HO：公告与精选的生效时间

2026-12-01。本批仅修改 `community-web` 工作区，使用新建临时合成 SQLite 和 TestClient；未部署活动 v6/v7，未操作真实数据、L188、编辑器、移动端或 L171 运维。工作区同时含此前未提交的 HL/HN 等改动。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W6-04 公告 | 发布后按当前时间窗口显示，到期及撤下后隐藏 | 原首页误用固定榜单时点，生效时仍不显示；修改后受控时钟覆盖开始前、开始、结束及撤下；另用系统时钟实际发布并读取合成公告，核对其发布时间落在请求前后 | Windows、Python 3.12.13、临时合成 SQLite、TestClient；除系统时钟用例外使用受控时间 | [测试](../../tests/test_content_clock_ho.py)、[修复前失败日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/48494cc0e5769f045da7c48e7a1eebe6/output.log)、[最终专项日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/d3d65d44340662b0cf4857f42e7fdf15/output.log) | 未部署活动 v6，未做浏览器和真机验收；系统时钟校准、代理缓存及跨服务失效另验 |
| W6-05 精选与推荐 | 首页精选、讨论推荐按当前时间窗口展示，撤下或到期后不再显示精选理由 | 固定榜单时点不阻止首页精选或讨论推荐在开始时出现；结束后、站务撤下后精选理由消失。已过期公开主题仍可能作为普通同专题候选 | 同上，受控时钟、站务 API、HTML 文本及多次推荐轮换 | [测试](../../tests/test_content_clock_ho.py)、[既有规则](../featured-topics.md) | 不代表推荐排序、所有缓存、真实身份或活动演示完成；真实设备待验 |
| W6-03 榜单兼容 | 固定演示榜单统计时点不被公告时钟修改 | 上述操作期间首页 API `statsAsOf` 仍为 `2026-11-24T08:00:00Z`；榜单、活动时钟回归另跑 | 合成数据、TestClient | [测试](../../tests/test_content_clock_ho.py)、[HN 回执](activity-clock-hn.md) | 固定统计仅是演示口径而非历史快照；其他依赖该时点的功能尚须分别核查 |

最终专项 **2 passed / 1 warning**（3.25 秒）；最终相关组合 **71 passed / 1 warning**（46.73 秒），[组合日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/d58d5e185b0ed29fd1200a350e0a92e1/output.log)。警告为现有 Starlette TestClient/httpx 弃用提示。这不是全站回归，安全回退仍未通过。

命令：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_content_clock_ho.py
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_content_clock_ho.py tests/test_site_notices.py tests/test_featured_topics.py tests/test_activity_clock_hn.py tests/test_hot_periods.py tests/test_read_path.py tests/test_topic_placement.py tests/test_moderation_withdrawal.py
```

SHA-256：`main.py` `C1B3F398C156EE9D157696C52513F9618A953D9D0D6F2F69232B4A188CFC7920`；`test_site_notices.py` `08C41B3A0B995E5664EF21F6EC21660D43814D95D3845D798905F31D274F57D9`；`test_featured_topics.py` `ABE7DE9CDDCF37DBEE1B154ECB4BA5435A3877D782E4DD3397C39FEC48C2A57A`；`test_content_clock_ho.py` `CB3CBE810A189630E398DC81431555C140CD03E001E3F87C02E5E99ADD890C3E`。这些摘要不证明整个工作区已冻结，也不代表活动进程的版本。
