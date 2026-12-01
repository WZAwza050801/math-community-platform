# L32 小程序投稿异步换号隔离

日期：2026-11-26。环境：Windows、Node 22.23.2、Python 3.12 / uv、Flutter 3.50.1。验收使用合成账号和临时 SQLite。

## 修改

- 小程序发表证明、引用质疑、退回修订共用编辑器，在提交前记录当前用户、会话令牌与会话代数；状态查询及发送返回后核对，换号时停止旧操作，不用新账号重放原稿，也不覆盖新账号草稿。
- 返回编辑页面或操作时发现账号变化，会清除页面中旧账号的标题、正文和引用片段，提示重新打开。若只是同账号会话变化，保留待确认状态，提示重新确认。
- 修改 `community-mobile/miniprogram/pages/composer/index.js`、`community-mobile/miniprogram/test/submission_recovery.test.js`、本记录和根目录 `SESSION_LANES.md` L32 行。

## 验收

- 根目录 `. .\enter-community-env.ps1`，在 `community-mobile/miniprogram` 执行 `node --test`：**38 passed、1 skipped**（实站可选用例）。新增受控异步测试模拟状态查询期间换号和写入响应期间换号，验证不会额外 POST、不会覆盖 B 的草稿、旧正文不会留在页面。
- `node community-mobile/scripts/joint_acceptance.mjs`：**ok: true**；三端同一合成账号和临时 SQLite，问题 Q-A 仍为 `pending_verification`。联合脚本核对对象、提交及状态，不等于微信 GUI 换号实测。
- 本轮未改 WXML；L26 对 16 个 WXML 的原生编译结果仍可参考。开发者工具 GUI 整工程编译、微信真机和真实 AppID 仍待验。Flutter 代码和 Android APK 未在本轮修改或重新构建；L31 的构建证据见 L31。

## 同步

本轮两项代码/测试文件及本记录逐项哈希核对后同步至独立本地 Git 快照，提交号见 L32 车道。仅本机提交，不推送；未改锁文件、服务器检出或正式研究库。
