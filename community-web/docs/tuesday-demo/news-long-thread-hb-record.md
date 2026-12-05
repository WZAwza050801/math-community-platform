# L184-HB 新闻到长帖楼层回链

日期：2026-12-01。仅验收，不修改网站源码或活动演示。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W1-03/07 新闻回链 | 新闻进入指定公开楼层；楼层撤下后不再提供关联且旧链接不泄露正文 | 100/1,000 楼各在两种宽度、脚本开启/关闭下通过；撤下通过直接更新合成库模拟。旧 hash 分别加载 98/998 个公开楼层；直接访问窗口链接均为 20 楼。 | Windows、v6 冻结 `site_app`、新建合成 SQLite、动态回环 HTTP、匿名、Chrome 158.0.8127.37 无头，1100×844 / 390×844 | [运行脚本](news-long-thread-hb-run.py)、[浏览器检查](news-long-thread-hb-browser.py)、[结果](news-long-thread-hb-result.json)、[窄屏截图](news-long-thread-hb-1000-390.png) | 非活动站、真实历史数据或真机；没有实测站务撤下操作、多账号、网络性能、Firefox 及完整返回路径。新闻入口仍使用旧 hash，加载全帖的取舍交 L182 协调；W1-03/05/07 不能据此整卡完成。 |

## 方法与边界

- 冻结 `site_app` 的文件哈希在执行前后均与活动 v6 创建时的清单一致；清单文件 SHA-256 为 `ba063886a6f997a06dabb71389d97eeb727fa59ea9bc94d62ef35d0e4933d5c5`。这不是正在运行的进程字节级证明，也不是全仓冻结。
- 使用冻结夹具分别新建 100、1,000 楼，新闻关联改为合成公开第 70 楼。页面点击后的实际 URL 为 `/discussions/102#post-70`，目标楼在视口中；待审、撤下及回复后可见的合成文字未出现在当次页面文本中。
- 每个库直接将第 70 楼标为 `withdrawn` 后，新闻页不再提供该楼链接、新闻 API 的 `discussion` 为 `null`；旧 hash 页面不显示该楼或其正文，目标楼 API 返回 `targetState=withdrawn` 且不含该正文。此测试不等于站务 UI 或跨服务缓存验收。
- 本次运行后服务线程及监听套接字已关闭，临时目录 `C:\Users\31168\AppData\Local\Temp\l184-news-hb-kfje3fse` 保留。活动 v6 端口仍监听，但本次没有操作该服务或其数据。
- 运行脚本结果文件以独占方式创建；截图路径固定，重跑前需指定新的证据目录或先保护既有截图，避免覆盖。测试未测加载时间，不能由楼数差异推断具体性能。

## 证据摘要

| 文件 | SHA-256 |
| --- | --- |
| `news-long-thread-hb-run.py` | `E98405AAD48BE7896A592A5069162EA936C38FA25D1EA410FE16757BCEB6EC9D` |
| `news-long-thread-hb-browser.py` | `23E1A8784CF2E057E3F3A8B6189A2F618ADB281ACBA9950EAB12E76076793376` |
| `news-long-thread-hb-result.json` | `5EE065DE113DEA3DEF5370B25C4E400DE8BAD9C61C2AC989D6E89736351E738C` |
| `news-long-thread-hb-1000-390.png` | `5B4DB3C21E416EAFC3A6FA243D171A5D875231FD15D01A7139A502F96D4A237B` |
