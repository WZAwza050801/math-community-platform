# L24 Windows 工作记录：小程序退回稿正文缺失保护

日期：2026-11-26。车道：L24。环境：Windows 11、Node 22.23.2。仅使用合成数据；不访问微信账号、服务器检出或正式研究库。

## 实现

- 小程序从本人发布列表打开修订时，要求退回稿正文是字符串且版本为有效正整数。
- 正文或版本缺失时显示刷新提示，不创建空白修订草稿，不跳转编辑器，也不覆盖此前保存的稿件。
- 可用正文按原样和服务端版本保存，修订路由使用同一个版本号。

## 修改文件

- `community-mobile/miniprogram/pages/me/index.js`
- `community-mobile/miniprogram/test/me_revision.test.js`
- `community-mobile/WINDOWS_WORKLOG_L24.md`
- 根目录 `SESSION_LANES.md` 的 L24 行。

## 验收

- 在 `community-mobile/miniprogram` 执行 `node --test`：**34 passed、1 skipped**。新增回归先验证正文和版本进入编辑器，再移除模拟接口中的正文，确认没有导航、原草稿保持不变并显示刷新提示。
- 本轮只改小程序 JavaScript 与纯逻辑测试；未改 WXML，无需重跑 WXML 编译。上一轮 WXML 原生编译器结果为 16/16 通过。

## 同步

- 本轮三个项目文件逐项校验 SHA-256 后同步至独立 `community-local-baseline`，本地提交，不推送。根目录 `SESSION_LANES.md` 不在快照内。
- 未修改 `uv.lock`、`pubspec.lock`、服务器检出、生产研究库或远端仓库。
