# L33 小程序本人页面会话隔离

日期：2026-11-26。环境：Windows、Node 22.23.2、Python 3.12 / uv、Flutter 3.50.1。测试使用合成账号和临时 SQLite。

## 修改

- “我的”页面切换账号时立即清空上一账号的主题、回复、通知、风评、资料和输入项。页面逐次读取时核验账号、令牌及会话代数，并以请求序号忽略较早响应，避免迟到数据覆盖当前账号。
- 退出或注销请求返回前若已换号，忽略旧回执，不将新账号的会话和草稿覆盖成旧账号的退出结果。
- 修改 `community-mobile/miniprogram/pages/me/index.js`、新增 `community-mobile/miniprogram/test/me_session.test.js`、本记录与根目录 `SESSION_LANES.md` 的 L33 行。

## 验收

- 在项目根目录加载 `. .\enter-community-env.ps1`，在 `community-mobile/miniprogram` 执行 `node --test`：**41 passed、1 skipped**（实站可选用例）。受控异步测试覆盖 A 的个人数据迟到、A 退出回执迟到、A 注销回执迟到时 B 的页面、会话和草稿不被覆盖。
- `node community-mobile/scripts/joint_acceptance.mjs`：**ok: true**；三端同一临时数据库与合成账号，Q-A 仍 `pending_verification`。联合脚本未进行微信 GUI 换号操作。
- 本轮未改 WXML 或 Flutter；微信开发者工具 GUI、真机和真实 AppID 仍待验，Android 构建沿用 L31。

## 同步

代码、测试和本记录逐项 SHA-256 核对后同步到独立 `community-local-baseline`，仅本地提交；提交号见根目录 L33 车道。未推送，未改锁文件、服务器检出或正式研究库。
