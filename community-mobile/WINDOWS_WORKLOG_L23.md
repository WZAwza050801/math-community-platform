# L23 Windows 工作记录：退回稿正文与 Flutter 修订闭环

日期：2026-11-26。车道：L23。环境：Windows 11、Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Android SDK API 35/36、微信开发者工具自带 WXML 编译器。仅使用临时 SQLite 与合成账号；未访问服务器检出、生产研究库或远端仓库。

## 实现

- `GET /api/v1/me/posts` 对主题作者本人返回退回主题的 `sourceMarkdown`，其他状态返回 `null`；响应加 `Cache-Control: private, no-store`。跨账号不能读回退回稿正文。
- 小程序“我的”页修订入口将主题编号、当前版本和原稿正文存入修订草稿，再打开编辑器。正文读取失败时不伪造空稿。
- Flutter App 增加本人发布列表和退回稿入口，编辑器预填服务器返回的原稿；重交时携带主题版本和稳定 `intentId`。响应未知后先查服务端状态，已落库则恢复结果且不重复提交；未命中才以原请求重放。切换账号或退出会清理账号绑定的修订草稿。
- 增加真实隔离服务测试，覆盖退回稿仅作者可读、App 重交、其他账号不可见、另一位站务通过，以及问题 Q-A 继续保持 `pending_verification`。
- 没有更改审核规则、正式问题状态、微信 AppID、服务器检出或发布配置。

## 修改文件

- `community-web/site_app/writes.py`
- `community-web/tests/test_governance.py`
- `community-mobile/contracts/README.md`
- `community-mobile/miniprogram/pages/me/index.js`
- `community-mobile/miniprogram/test/me_revision.test.js`
- `community-mobile/app/lib/community_api.dart`
- `community-mobile/app/lib/read_path.dart`
- `community-mobile/app/test/widget_test.dart`
- `community-mobile/app/test/live_api_test.dart`
- `community-mobile/WINDOWS_WORKLOG_L23.md`
- 根目录 `SESSION_LANES.md` 的 L23 行。

## 验收

工具环境从项目根目录加载：

```powershell
. .\enter-community-env.ps1
$env:FLUTTER_STORAGE_BASE_URL = "https://storage.flutter-io.cn"
$env:PUB_HOSTED_URL = "https://pub.flutter-io.cn"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
```

- 网站：在 `community-web` 执行 `uv run --locked pytest -q`，**34 passed**；保留一条既有 Starlette/httpx 弃用警告。新增测试核对退回稿正文仅作者可读、no-store 和跨账号隔离。
- 小程序：在 `community-mobile/miniprogram` 执行 `node --test`，**34 passed、1 skipped**。跳过项需显式设置 `COMMUNITY_LIVE=1`；新增纯逻辑测试确认修订入口保留正文和版本。
- 跨端夹具：`node community-mobile/scripts/cross_check.mjs` 与 `node community-mobile/scripts/joint_acceptance.mjs` 均返回 `ok: true`。网站、小程序、Flutter 是同一 `user-a`，读写同一临时 SQLite；主题 117/118 双向可读，102#3、Q-A、source-01 与热帖顺序一致，Q-A 仍为 `pending_verification`。
- 微信 WXML：使用 `wcc.exe -d -o NUL` 编译 `miniprogram/pages/` 下 **16/16** 模板通过。未通过 IDE 点击执行完整项目编译或预览。
- Flutter：`flutter pub get --enforce-lockfile` 在配置项目 README 所列 Flutter/Pub 镜像后成功。`pubspec.lock` SHA-256 仍为 `2060DA422F76E8D10B703A9B8FB71E2A62172721AA976FC3821C935FB4CF8D56`。`flutter test --concurrency=1`：**18 passed、1 skipped**（联合用例由脚本单独执行）；`flutter analyze`：`No issues found!`。新增用例真实启动隔离网站，完成退回、App 读回与修订、审核通过，且问题状态没有变化。
- Android：在 `community-mobile/app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`，**BUILD SUCCESSFUL**。APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，182,609,791 字节，SHA-256 `5E5AEAFF1859D1669419845BDF584B85D7F4BF41D362C43E8D039040B937DB6A`；API origin 为 `http://10.0.2.2:8000`。Android 35 AVD `app01-poc` 安装启动成功，确认前台 `MainActivity`、App 进程及首页导航标签后关闭模拟器。当前没有实体 Android 手机。
- 演示网站 `http://127.0.0.1:8000/health/live` 返回 `{"status":"live"}`。

## 限制与后续

- 微信工具原生编译器通过 16 个 WXML 模板，但本轮没有重做 GUI 全工程编译、模拟器预览或体验版上传；用户已登录的小程序仍使用 `touristappid`，真实 AppID 与真机流程未验。
- Android 仅完成 API 35 AVD 安装启动烟测，没有实体设备验收。iOS/Mac、正式平台凭据、真实论坛/邮件、服务器部署和生产研究库不在本轮可验证条件内。
- 本机 Git 基线为独立快照；本轮代码与工作记录按文件哈希逐项同步并只在本地提交。没有自动同步到原目录、服务器检出或远端。

## 同步

- `community-local-baseline` 中 L22 的基线为 `2452801`。L23 的 10 个项目文件复制前后逐项核对 SHA-256，`git diff --check` 通过后本地提交，不推送。
- 根目录 `SESSION_LANES.md` 不属于快照，L23 状态和本地提交号记录在该文件。
- `uv.lock`、`pubspec.lock` 未改；服务器 `math-research-platform/source` 和正式研究库未改。
