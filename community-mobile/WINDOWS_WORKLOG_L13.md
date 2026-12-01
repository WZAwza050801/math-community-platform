# Windows 微信开发者工具首轮验收（L13）

日期：2026-11-25。范围：微信小程序现有工程导入与本机模拟器初验。使用本机合成数据，不使用正式研究库或服务器。

## 已完成：准备本地演示服务

- 核对 `community-mobile/miniprogram/README.md`、`project.config.json` 和 `app.js`。小程序工程目录为 `community-mobile/miniprogram/`；项目配置当前使用 `touristappid`，默认 API 地址是 `http://127.0.0.1:8000`，`useFixture` 为 `false`。
- 为开发者工具预览启动隔离网站：`SITE_ENV=dev`、`DEMO_FIXTURES=1`，SQLite 位于系统临时目录 `math-community-mini-devtools-20261125.sqlite`，监听 `127.0.0.1:8000`。
- 环境：Windows PowerShell，网站使用项目 `uv.lock` 管理的环境。启动命令：

  ```powershell
  $env:SITE_ENV='dev'
  $env:DEMO_FIXTURES='1'
  $env:COMMUNITY_DB="$env:TEMP\math-community-mini-devtools-20261125.sqlite"
  uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 8000
  ```

- 检查命令：`Invoke-RestMethod http://127.0.0.1:8000/health/live` 与 `Invoke-RestMethod http://127.0.0.1:8000/api/v1/home`。结果：健康状态 `live`；首页含 2 条新闻和 10 条热帖，首条为“学院简讯：数论讨论进入第三楼”。
- 网站进程在本轮 Codex 命令会话中以前台方式运行，监听回环地址；结束本轮演示时通过该会话发送 Ctrl+C 停止。

## 已完成：小程序实站逻辑复验

- 从工作区根目录执行 `. .\enter-community-env.ps1` 后，在 Node 22.23.2 下运行 `node --test`，设置 `COMMUNITY_LIVE=1` 与 `COMMUNITY_ORIGIN=http://127.0.0.1:8000`：18 passed、0 failed、0 skipped。
- 执行 `node community-mobile/scripts/cross_check.mjs`：`ok: true`；网站热帖顺序为 102、101、103–110，讨论为 102 第 3 楼，问题 Q-A 状态为 `pending_verification`，来源 `source-01` 关联 Q-A，搜索首项为 Q-A。
- 微信开发者工具 Nightly v2.01.2601082 已安装并在本机运行；最近一次窗口检查显示主窗口已进入工具。项目导入和编译尚未验证。
- 查询微信开发者工具 CLI 时，工具提示 IDE 服务端口已关闭，并要求在微信开发者工具设置中手动启用。未启用该端口，因此 CLI 登录状态和项目状态无法读取；可以继续通过 GUI 导入项目。

## Windows 回归复核

- 网站：`uv run --locked pytest -q`，30 passed；保留一条既有 Starlette/httpx 弃用警告。
- Flutter：`flutter test --concurrency=1`，11 passed；`flutter analyze`，`No issues found!`。
- Android：标准 `flutter build apk --debug --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 首次因 Google Maven 的 TLS 握手失败。设置 README 指定的 `FLUTTER_STORAGE_BASE_URL` 与 `PUB_HOSTED_URL` 后，`flutter pub get --enforce-lockfile` 成功；使用 `android/gradle-mirrors.init.gradle` 执行 Gradle `assembleDebug` 成功，退出码 0。产物 `app/build/app/outputs/flutter-apk/app-debug.apk`，182,581,392 字节。`pubspec.lock` 的 SHA-256 仍与独立基线一致。`adb devices` 当前无连接设备，本轮没有新增 Android 真机/模拟器验收。

## 待验收

- 用户已填写小程序基本信息；是否已提交以及正式 AppID 是否可用尚未确认。
- 将开发者工具导入目录填写为 `D:\数学研究平台开发\community-mobile\miniprogram`。若尚无正式 AppID，工程中的 `touristappid` 用于本地初步导入；不要把此结果记为微信真机或体验版验收。
- 等待首次编译与模拟器页面检查结果。检查新闻首页、讨论 102 第 3 楼、问题 Q-A、来源 `source-01` 和返回原楼；确认公式局部横向滚动、空/错误/撤下状态。微信工具操作、真机登录、分享、正式网络域名仍单独记录。

## 同步状态

本轮没有修改业务源码。L13 记录、Acceptance 和小程序 README 已同步到独立的 `community-local-baseline` 并作本地提交；原工作目录仍是日常开发目录，服务器检出未修改。生成的 APK 留在原工程 `community-mobile/app/build/` 下，不纳入基线。

## 2026-11-26 复验增补

- 网站回归：`uv run --locked pytest -q`，30 passed，1 条 Starlette/httpx 弃用警告。
- 小程序：Node 22.23.2 下实站 `node --test`，18 passed、0 failed、0 skipped；`node community-mobile/scripts/cross_check.mjs` 返回 `ok: true`，热帖顺序 102、101、103–110，102#3、Q-A `pending_verification`、`source-01` 和搜索首项一致。
- Flutter：`flutter test --concurrency=1`，11 passed；`flutter analyze` 无问题。
- Android：Flutter CLI 构建因 Google Maven TLS 握手失败。按 README 使用 `gradle-mirrors.init.gradle`，并以 `-Pdart-defines` 传入 Base64 编码的 `COMMUNITY_ORIGIN=http://10.0.2.2:8000`，`gradlew.bat assembleDebug` 成功，退出码 0。最新模拟器 APK 为 `app/build/app/outputs/flutter-apk/app-debug.apk`，182,581,376 字节，SHA-256 `F552AD1240C316536D9572B633B524430669572734E9D355575102903C31DE91`。根目录与独立基线的 `pubspec.lock` SHA-256 同为 `2060DA422F76E8D10B703A9B8FB71E2A62172721AA976FC3821C935FB4CF8D56`。
- AVD `app01-poc`（Android 35、x86_64、1080×2400）无窗口启动，安装最新 APK 成功。UI 树依次确认首页新闻与十大热帖、新闻详情、讨论 102#3、问题 Q-A（总体状态“待核验”及证据时间线）、来源 `source-01`，随后返回原 102#3。网站日志对应的新闻、讨论、问题、来源接口均为 HTTP 200。讨论页公式区是独立 `HorizontalScrollView`，视口 `[42,1884][1017,2042]`，宽 975 px，小于 1080 px 设备宽度。验收后通过 `adb emu kill` 关闭模拟器。
- 这属于 Android 模拟器验收，不是实体手机验收。实体设备当前未连接；微信开发者工具导入/编译及微信真机仍待单独验收。
- 本地基线复核：`community-web/`、`community-mobile/`、`community-design/`、公开试样及环境入口共 255 个已跟踪工程文件，与原工作目录 SHA-256 全部一致；基线在 `5637bfe` 清洁。根目录 `PROJECT_GOVERNANCE.md` 在快照中仍是较早的 L10 环境记录；此为既有顶层文档差异，不在 L13 写入范围，未改。快照自有 `.gitignore`、`BASELINE.md` 不属于原工作目录。未推送，服务器检出未改。

## 2026-11-26 Mac 交接文档更新

- 更新 `community-mobile/app/MAC_HANDOFF.md`：明确原工作目录与本地 Git 快照的关系、记录并传递同一 commit 的方法；网站使用 `uv sync --locked --python 3.12`，Flutter 使用 `flutter pub get --enforce-lockfile`，列出 Mac/iOS 模拟器和实体设备的验收顺序。
- 更新 `community-web/README.md`：将旧的 `D:\flutter` 路径更正为 `C:\DevToolchain\Flutter`，列明 Flutter/Dart/Android SDK 基线及模拟器 APK 的 API 地址和产物归属。
- 仅做文档静态核对：代码围栏成对、Mac 手册涉及的项目目录与 W07 公开试样在快照中存在。没有 Mac/Xcode，本轮未运行任何 iOS 构建或模拟器命令。
- 两份文档已同步到 `community-local-baseline` 本地提交 `1675696`；未推送，服务器检出未改。

## 2026-11-26 当前工作区复核

- 网站 `uv run --locked pytest -q`：30 passed，1 条既有 Starlette/httpx 弃用警告；L14 专项测试 11 passed，负载记录在 `community-web/ops/performance.md`。
- 小程序 Node 22.23.2 实站 `node --test`：21 passed、0 failed、0 skipped；新增静态结构测试覆盖 16 个 `app.json` 路由文件、项目 JSON 和 JavaScript 语法。`node community-mobile/scripts/cross_check.mjs` 返回 `ok: true`，核对热帖顺序、102#3、Q-A 状态、来源关联与搜索首项。参与流程测试在临时 SQLite 上启动隔离网站；实站一致性用例只读取数据并创建演示登录会话。静态检查不代表微信工具已编译。
- Flutter `flutter test --concurrency=1`：11 passed；`flutter analyze`：No issues found。
- Android 在 `community-mobile/app/android` 运行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`，`BUILD SUCCESSFUL`。当前 APK `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk` 为 182,580,750 字节，SHA-256 `F552AD1240C316536D9572B633B524430669572734E9D355575102903C31DE91`，API origin 是 `http://10.0.2.2:8000`。`adb devices -l` 无连接设备；既有 Android 35 AVD 验收不等于实体手机验收。
- 微信开发者工具进程仍在运行。`cli.bat islogin` 确认 IDE Service Port 关闭并要求在 GUI 中手动确认；本轮取消，没有更改安全设置。基本信息是否已提交和正式 AppID 尚未确认，项目导入、GUI 编译和页面验收待后续执行。
- 网站、小程序逻辑、Flutter/Android 代码没有因本轮复核而改动。下一步需用户确认基本信息已提交，然后可在开发者工具 GUI 导入 `community-mobile/miniprogram/`，以 `touristappid` 做本机编译；Service Port 只影响 CLI 自动化，手动 GUI 操作不依赖它。本轮未开启该端口。

### 2026-11-26 本轮复验

- 环境：工作区根目录 dot-source `enter-community-env.ps1`；网站使用 `uv.lock` 的 Python 3.12 环境，Node 22 与 Flutter 3.50.1 使用 C 盘共享工具。
- 网站：`uv run --locked pytest -q`，30 passed，1 条既有 Starlette/httpx 弃用警告。
- 小程序：在 `community-mobile/miniprogram` 设置 `COMMUNITY_LIVE=1`、`COMMUNITY_ORIGIN=http://127.0.0.1:8000` 后 `node --test`，21 passed、0 failed、0 skipped；`node community-mobile/scripts/cross_check.mjs` 返回 `ok: true`，十条热帖顺序、102#3、Q-A `pending_verification`、`source-01` 关联和搜索首项一致。测试只使用本机合成演示服务。
- Flutter：`flutter test --concurrency=1`，11 passed；`flutter analyze`，`No issues found!`。Live API 测试在隔离临时 SQLite 上验证同一社区 UID、证明幂等重试、引用与通知、举报/申诉、屏蔽和注销。
- Android：在 `community-mobile/app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`，`BUILD SUCCESSFUL`。APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，182,580,750 字节，SHA-256 `F552AD1240C316536D9572B633B524430669572734E9D355575102903C31DE91`，API origin 为模拟器地址 `http://10.0.2.2:8000`。
- 当前设备检查：`adb devices -l` 没有连接设备；既有 Android 35 AVD 阅读路径可作模拟器证据，不算实体手机验收。微信开发者工具进程仍在，但当前标题窗口为“下载进度提示”，没有观察到项目编辑窗口；本轮未操作用户微信后台、未开启 Service Port、未导入或编译小程序。
- 本轮未改业务源码。开发者工具导入/编译与模拟器页面检查、基本信息是否已提交、正式 AppID 及微信真机仍待确认；网站/小程序逻辑/Flutter 测试与 Android debug 构建已复跑通过。
