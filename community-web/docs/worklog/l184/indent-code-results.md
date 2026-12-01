# L184-BN 缩进代码与公式验收

2026-11-29，本机 Windows；站点分别使用 `127.0.0.1:18941`、`18940`、`18939` 和独立合成库 `%TEMP%/community-l184-indent-code-v1.sqlite`、v2、v3，不连接实际用户数据。含代码和公式的 Markdown 源码经网页输入和提交；合成账号为乔北、林安、魏薇和站务。最终 Unicode 偏移修复后使用 v3 重跑。

| 浏览器 | 视口 | 普通与引用回复 | 草稿刷新、整篇预览、发表 | 主题退回修改、重投和通过 |
|---|---|---|---|---|
| Chromium 158 | 1100×844 | 通过 | 通过 | 通过 |
| Chromium 158 | 390×844 | 通过 | 通过 | 通过 |
| Firefox 159 | 1100×844 | 通过 | 通过 | 通过 |
| Firefox 159 | 390×844 | 通过 | 通过 | 通过 |

`indent-code-unicode-browser.js` 验证源码开头的四空格代码、代码里的 `$$...$$` 与 `\(...\)`、实际行内公式、受限代码、引用元数据及访客 API；引用回复额外包含 U+2028。`indent-code-unicode-topic-browser.js` 验证主题的预览、站务退回、作者修订和审核后的源码，修订包含 U+2028。截图 `indent-code-unicode-{chromium,firefox}-{1100,390}-{reply,quote}.png` 及 `indent-code-unicode-topic-{chromium,firefox}-{1100,390}.png`。

`indent-code-unicode-mini.cjs` 接真实隔离网站 API，用小程序现有 `discussionView` 模型检查带 U+2028 的代码文字和访客、未回复者、待审回复者、公开回复者、作者及站务权限。为创建待审回复，仅对本卡隔离库将测试读者设为已验证并开启测试专题回复审核，再通过站务 API 批准。浏览器截图与 Node 模型测试不等于微信真机。

Flutter 3.50.1 使用 `%TEMP%/community-l184-indent-flutter-v1` 中的只读工程副本与该隔离 API 的访客、作者响应，390 和 1100 宽度各检查带 U+2028 的代码、公式和受限内容，共 4 项通过；原 L169 工作区未修改。复验脚本及最终合成响应分别为 `indent-code-unicode-flutter-test.dart`、`indent-code-unicode-fixture-{guest,author}.json`。对应的原 App 源码及锁文件哈希与先前副本核对一致；这不是 Android/iOS 真机测试。

先前旧版基线 `community-local-baseline@7db30a2` 创建的 23 条合成公开帖子，经 `old-content-audit.py` 只读比较无变化；这不覆盖真实历史库，旧帖中实际含缩进代码或嵌套围栏时可能改变显示。固定本机样例 40,000 字符缩进代码约 12ms、39,600 字符围栏约 100ms、45,000 字符普通段落约 103ms；40,000 字符交替代码和普通段落的重复扫描由约 3,444ms 降为约 201ms。均为本机单次样例，非并发负载测试或 CC98 对照。最终相关专项 199 项及网页全站 754 项通过；独立服务和本卡浏览器均已关闭。
