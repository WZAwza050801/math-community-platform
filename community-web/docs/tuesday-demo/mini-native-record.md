# 小程序开发者工具检查（L184-GM）

2026-12-01，本机 Windows、微信开发者工具 Nightly 2.01.2601082、运行基础库 3.18.1、游客 AppID；项目为 `_scratch/l184-mini-devtools-v1/miniprogram` 独立副本。未上传、发布、清除原项目缓存或修改活动演示。

微信自带编译工具对副本检查 **19 个 WXML、3 个 WXSS、34 个业务 JavaScript，错误 0**，[日志](mini-native-static.log)。MCP compile 曾报 `compiled=true`，但同时出现 `× Preview`、空编译信息且未启动页面；不能据此认定通过。通过独立 IDE 调试端口触发模拟器编译后，实际加载项目和新页面。

在小程序 AppService 用合成响应替换指定 `wx.request` 后，程序化导航到已批准问题页：页面渲染中文陈述、单独 LaTeX 公式、原文、来源和关联讨论；点击动作以调用页面方法模拟，随后观察到讨论 5 第 2 楼可见，关联 OP-000001 显示，上一问题页内容已在 `onHide` 清空。[问题页截图](mini-native-published.png) · [打开](mini-native-open.cjs) · [返回](mini-native-floor.cjs) · [读取状态](mini-native-observe.cjs)。这是运行在开发者工具中的模拟数据和程序化调用，不是触摸点击、真实接口或真机；真实 v6 HTTPS 与 Node 模拟客户端的联验另见 [L184-GL](mini-published-record.md)。

本机 WaterTian 0.9.22 的 automator 最初显示 WebSocket 就绪，但导航连续超时；转用 CDP 驱动本轮独立 IDE。5 秒 CDP 检查记录 2 个错误（微信 SdkReport 连接关闭、未启动的 `127.0.0.1:8000` 首页 API 连接拒绝），4 个警告（`text selectable` 弃用、游客模式、未检查合法域名、SharedArrayBuffer）；采集可回放历史日志，不能宣称运行时无错误。自动化 SDK、实体设备、生产网络和真实账号尚未验收。

后续 L184-GN 使用模拟器真实 `wx.request` 和 v6 合成测试身份完成问题回链及返回：[联验记录](mini-live-native-record.md)；真机和触摸仍待验。
