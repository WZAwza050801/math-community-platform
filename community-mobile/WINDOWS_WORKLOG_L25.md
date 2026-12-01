# L25 Windows 工作记录：小程序与 Flutter 本人回复列表

日期：2026-11-26。车道：L25。环境：Windows 11、Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Android SDK API 35/36、微信开发者工具 WXML 编译器。验收使用合成账号与隔离 SQLite；未访问服务器检出、正式研究库或远端仓库。

## 实现

- `GET /api/v1/me/posts` 的 `replies` 统一为 `topicId`、`postNumber`、`topicTitle`、`state`、`sourceMarkdown`。列表仍只包含当前账号的回复，响应使用 `Cache-Control: private, no-store`。
- 小程序“我的”页新增“我的回复”，显示主题/楼层、审核状态和短摘录；点击后用稳定 ID 重新读取目标楼层。退出、注销和换号会清空旧账号的回复列表；缺失或错误楼层编号时不导航。
- Flutter“我的”页增加相同回复列表和楼层返回路径。退出、注销和换号清理旧账号回复；重新打开楼层时由公开讨论接口读取最新权限与状态。
- 问题档案 Q-A 状态未被回复列表或其他写入改变。

## 修改文件

- `community-web/site_app/writes.py`
- `community-web/tests/test_governance.py`
- `community-mobile/contracts/README.md`
- `community-mobile/miniprogram/pages/me/index.js`
- `community-mobile/miniprogram/pages/me/index.wxml`
- `community-mobile/miniprogram/test/me_replies.test.js`
- `community-mobile/app/lib/read_path.dart`
- `community-mobile/app/test/widget_test.dart`
- `community-mobile/app/test/live_api_test.dart`
- `community-mobile/WINDOWS_WORKLOG_L25.md`
- 根目录 `SESSION_LANES.md` 的 L17、L25 行。

## 验收

- 网站：`uv run --locked pytest -q`，**35 passed**，有一条既有 Starlette/httpx 弃用警告。新增用例验证本人回复字段、楼层 ID、原文、no-store 和跨账号隔离。
- 小程序：`node --test`，**36 passed、1 skipped**；跳过项需通过 `COMMUNITY_LIVE=1` 显式启用。新增路由用例确认回复打开原 `topicId/postNumber`，无效目标不跳转。
- 微信 WXML：`wcc.exe -d -o NUL` 编译 `miniprogram/pages/` 下 **16/16** 模板通过。
- 跨端：`node community-mobile/scripts/cross_check.mjs`、`node community-mobile/scripts/joint_acceptance.mjs` 均 `ok: true`；三端同为 `user-a` 并读写同一临时 SQLite，主题 117/118 双向可读，102#3、Q-A、source-01 与热帖一致，Q-A 为 `pending_verification`。
- Flutter：`flutter test --concurrency=1`，**19 passed、1 skipped**（联合用例由上面的脚本单独运行）；`flutter analyze`：`No issues found!`。新增 widget 测试从本人回复打开 102#3 并读取原楼；隔离服务测试确认 API 字段和回复文本。
- Android：在 `community-mobile/app/android` 执行项目 Gradle 镜像构建，**BUILD SUCCESSFUL**：

  ```powershell
  .\gradlew.bat assembleDebug --init-script .\gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="
  ```

  APK `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，182,611,653 字节，SHA-256 `EE1375A6A2720D3A1F6797D180BF158035B95DF11C287C2161DC5A7998A4C120`，API origin 为 `http://10.0.2.2:8000`。Android 35 AVD 使用 `emulator -avd app01-poc -no-window -no-audio -no-boot-anim` 启动，`adb install -r` 安装 APK，`adb shell monkey -p edu.example.mathcommunity.community_app 1` 启动应用；前台为 `.MainActivity`，进程和首页导航标签通过，之后关闭 AVD。无实体 Android 手机。

工具环境：项目根目录 `. .\enter-community-env.ps1`；Flutter 构建按 App README 设置 `FLUTTER_STORAGE_BASE_URL`、`PUB_HOSTED_URL`、`ANDROID_HOME`。网站演示服务 `/health/live` 返回 `{"status":"live"}`。

## 限制与同步

- 小程序本轮证明的是纯逻辑和原生 WXML 编译；尚未在微信开发者工具 GUI 重做整工程编译/模拟器走查，没有正式 AppID 或微信真机验收。
- Android 验收为 API 35 AVD，不代表实体设备；iOS/Mac、正式平台凭据、服务器部署和生产研究库仍未验。
- L25 十个项目文件逐项 SHA-256 同步至独立 `community-local-baseline`，`git diff --check` 后本地提交，不推送。具体提交号记录在根目录 `SESSION_LANES.md`。锁文件、服务器检出及正式数据未改。
