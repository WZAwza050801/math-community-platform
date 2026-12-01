# L117 移动端个人流与屏蔽管理

2026-11-27，Windows、Node 22.23.2、Python 3.12/uv、Flutter 3.50.1；微信开发者工具 Nightly 2.01.2601082 游客项目、基础库 3.18.1。仅合成账号与隔离临时 SQLite，不上传发布、不改正式数据。

## 问题与实现

网站已有个人流和屏蔽名单接口，但小程序与 Flutter 原来只提供手输用户名的屏蔽/解除，用户无法在移动端查看名单或验证过滤效果。

- `miniprogram/pages/me/index.{js,wxml}` 增加个人流与屏蔽名单，支持从名单解除。每项独立显示加载、空和失败状态；操作后重读，不把不完整回执当成功。请求、账号、服务和页面变化使用序列及会话保护；登录失效、本机状态不可读、离页后迟到响应不显示他人信息。已完成的旧操作迟到时重新核对名单。
- Flutter `app/lib/read_path.dart` 的“我的”增加“查看个人流与屏蔽名单”，从名单解除后重读；两个列表独立处理错误，换账号或会话失效清除。公开主题仍由讨论页重新检查可见性。屏蔽只影响本人的个人流，不改变公开讨论或对方风评。
- `community-web/site_app/writes.py` 为本人 `GET /api/v1/me/blocks` 补 `Cache-Control: private, no-store`；共用契约、两端 README 与 Mac 交接更新。小程序 `test/me_safety.test.js`、`test/participate.test.js`，Flutter 账号和联合测试及网站治理测试补充覆盖。新测试先复现缺失入口和缓存响应缺陷。

## 验收结果

- 根目录 `. .\enter-community-env.ps1`：网站 `uv run pytest -q` 197 passed、1 条已有第三方弃用警告；小程序 `node --test community-mobile/miniprogram/test/*.test.js` 289 passed、1 skipped；`wechat-local-check.ps1` 为 17 WXML、2 WXSS、30 JS、错误 0。
- Flutter `flutter test --no-pub --concurrency=1` 194 passed、2 跨端用例跳过；随后新增的登录失效与迟到名单专项单独通过。`flutter analyze --no-pub` 无问题。
- `node community-mobile/scripts/joint_acceptance.mjs` 两项跨端用例通过；Flutter 在隔离服务实际屏蔽/解除合成作者，核对个人流、名单和公开楼层。小程序独立隔离站测试也核对屏蔽前、屏蔽后、解除后的同一 102 号主题。请求乱序、换号、离页、401 和本机存储失败另有专项测试。
- 微信开发者工具连接独立 18957 测试站，以合成账号执行屏蔽和解除；运行时确实看到主题从个人流消失、名单出现用户、解除后主题恢复。渲染层检查过解除入口；此过程调用页面方法，不称作真人手动或真机验收。临时会话已清除、连接恢复 8000，18957 服务已停止。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；生成 APK 226,539,486 bytes，SHA-256 `8366C0F3EFB2FC5F0F57DF7A25ED512790267BDA754104E30AC6EE36956E169F`。上一 APK 备份在系统临时目录 `community-l117-previous-debug.apk`。本轮没有连接 Android 实体设备，也没有声称新包的 AVD 安装验收；上一轮 L116 的 AVD 回执不代表本轮新包实测。

## 交接

原演示服务 8000 未重启，因此新后端响应头只有重启后才生效；不能把已运行旧进程当成本次新后端。微信、Android 真机、真实身份和论坛、Mac/iOS 与正式发布需各自条件。

原工程为 `community-web`、`community-mobile`；本轮源码、测试及交接文件已同步 `community-local-baseline` 并做 SHA-256 核对。它是独立快照，不自动同步原目录或服务器；未推送、未修改服务器。
