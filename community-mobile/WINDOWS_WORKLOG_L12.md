# Windows 社区开发接手记录（L12）

## 2026-11-25：接手与基线

- 用户确认 L9 Cursor 会话已停止，接管 `community-web/` 与 `community-mobile/`，见根目录 `SESSION_LANES.md`。只读设计与研究库；使用本机测试 SQLite 和合成数据。
- 顺序：①复跑网站、小程序、Flutter 和 Android 基线；②核对新闻、专题、楼层、档案、来源与跨端身份/治理；③优先修正撤下、错误、返回和重复提交；④复跑联合验收、构建及交接。真实论坛及邮件、微信和 Mac、设备条件分别独立记录。
- Windows 项目入口 `. .\enter-community-env.ps1`：Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、uv 0.10.12；网站 `uv run --locked pytest -q`：29 passed，1 条 Starlette 弃用警告；小程序 `node --test test/read_path.test.js test/client_state.test.js test/participate.test.js`：9 passed；App `flutter test --concurrency=1`：6 passed。以上为接手时、代码变更前结果。
- App `flutter analyze`：1 条已有 `material.dart` 弃用提示，退出码 1。`android/` 目录 `./gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle`：BUILD SUCCESSFUL（修改前）；Gradle 报弃用警告。`%LOCALAPPDATA%/Android/Sdk/platform-tools/adb.exe devices` 未列出设备，不能认作真机验收。
- 实际 Flutter 的新闻详情、问题与部分专题仍读固定夹具；网站和移动端模拟接口测试不等同微信工具、Android 设备或真实论坛验收。
- 本地 Git 快照 `community-local-baseline` 当前 `20d8b54`，独立于原目录；服务器检出也独立。以下修改尚未同步两者。研究库和服务器未写入。

## App 撤下讨论不显示旧夹具

- `app/lib/read_path.dart`：有 API 时讨论加载不先显示本地夹具，重新读取时清除旧内容，服务端拒绝时显示错误；异步返回时检查页面仍存在。
- `app/test/widget_test.dart`：模拟讨论 API 返回 404，检查原楼和引用操作不再显示。修复前 `flutter test test/widget_test.dart --plain-name 'withdrawn discussion does not show fixture content'` 失败（仍显示 post-3）；修复后同命令 1 passed。
- 修改后 `flutter test --concurrency=1`：7 passed；Android 目录 `./gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle`：BUILD SUCCESSFUL，APK 位于 `app/build/app/outputs/flutter-apk/app-debug.apk`，无设备实测。限制：其他阅读页面仍需逐项接入真实 API，网络断开与重试、前台重新验证尚需继续检查；此项需同步独立 Git 基线，尚未同步。

## 跨端阅读路径续验与 API 对齐

- 网站：`community-web/site_app/main.py` 新增 `GET /api/v1/sources/{source_id}`，复用现有来源详情查询；`community-web/tests/test_read_path.py` 增加来源接口回归。未知 ID 返回 404。
- Flutter：`app/lib/read_path.dart` 将新闻、专题、讨论、开放问题档案、来源与搜索改为读取网站公开 API；API 错误/撤下时显示错误状态，不回退成过期夹具；保留问题事件的日期精度、适用范围和核验状态；从问题页返回已有讨论楼层复用原页面。讨论楼层撤下或读取失败时不显示引用/赞同/举报操作。
- Flutter 及小程序复验：`app/test/widget_test.dart` 增加撤下新闻/楼层、服务端问题和来源、空专题、返回原楼不重复请求等组件回归。`community-web`、`community-mobile` 的既有写作、身份、通知、举报/申诉、屏蔽及引用逻辑未改业务契约。
- 修改文件：`community-web/site_app/main.py`、`community-web/tests/test_read_path.py`、`community-mobile/app/lib/main.dart`、`community-mobile/app/lib/read_path.dart`、`community-mobile/app/test/widget_test.dart`、`community-mobile/app/README.md`、`community-mobile/app/MAC_HANDOFF.md`、`community-mobile/ACCEPTANCE.md`、本记录。

## 验收记录

环境：Windows PowerShell；根目录先执行 `. .\enter-community-env.ps1`。网站用 `SITE_ENV=test`、`DEMO_FIXTURES=1`、测试密钥及 `%TEMP%` SQLite 启动，只含合成数据；本机临时 HTTP 服务仅监听 `127.0.0.1:8000`，供小程序逻辑联调和 Android 模拟器使用。

| 范围 | 命令/操作 | 结果 |
| --- | --- | --- |
| 网站与后端 | `cd community-web; uv run --locked pytest -q` | 30 passed；有 1 条既有 Starlette/httpx 弃用警告 |
| 小程序纯逻辑 | `cd community-mobile/miniprogram; node --test` | 12 passed、1 skipped（需显式启用实站联调） |
| 小程序实站逻辑对照 | `$env:COMMUNITY_LIVE='1'; $env:COMMUNITY_ORIGIN='http://127.0.0.1:8000'; node --test` | 13 passed、0 skipped |
| 跨端样例一致性 | `cd community-mobile; node scripts/cross_check.mjs`（同一临时网站） | 热帖顺序、讨论 102 第 3 楼、问题 Q-A 的 `pending_verification` 状态及「数论」搜索首项与网站一致 |
| Flutter 组件/逻辑 | `cd community-mobile/app; flutter test --concurrency=1` | 11 passed |
| Flutter 静态检查 | `flutter analyze` | No issues found |
| Android debug | Android API 35 AVD `app01-poc`，构建安装后启动 | BUILD SUCCESSFUL；APK 成功安装至 `emulator-5554`。从首页新闻进入讨论 102#3、Q-A、`source-01` 后返回原讨论楼，实际 API 阅读通过 |

Android 模拟器内访问宿主机需使用 `10.0.2.2`。本轮初次标准 Flutter 构建遇 Google Maven TLS 失败，使用仓库提供的 `gradle-mirrors.init.gradle` 重试成功。可复建命令（先在 `app` 执行 `flutter pub get --enforce-lockfile`，再进入 `app/android`）：

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$define = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('COMMUNITY_ORIGIN=http://10.0.2.2:8000'))
$target = (Resolve-Path '..\lib\main.dart').Path
./gradlew.bat -q -I gradle-mirrors.init.gradle '-Ptarget-platform=android-arm,android-arm64,android-x64' `
  "-Ptarget=$target" '-Pbase-application-name=android.app.Application' "-Pdart-defines=$define" `
  -Pdart-obfuscation=false -Ptrack-widget-creation=true -Ptree-shake-icons=true -Penable-hcpp=false assembleDebug
```

输出为 `app/build/app/outputs/flutter-apk/app-debug.apk`，该 APK 的服务地址固定为模拟器宿主别名 `10.0.2.2:8000`；真机需以开发机局域网地址重新构建。无实体 Android 手机验收。构建期间 Gradle 对旧 API/Kotlin 插件发出弃用警告。

## 交接与限制

- 微信页面、接口客户端与共享业务对象已有代码；纯逻辑和实站数据契约测试通过。本机未安装/启动微信开发者工具，也没有 AppID 和微信真机，因此页面布局、微信导航/授权与真机网络仍未验证。不得把 node 测试记作微信工具验收。
- Discourse、邮件验证码和申诉通知的外部闭环需要真实测试论坛及邮件凭据；本轮只验证本地合成环境。正式域名、HTTPS、服务器部署和生产研究库均未改动。
- iOS 留给 Mac；需在 Mac/Xcode 上重跑共享 Flutter 测试及 iOS 模拟器/签名/真机验收。Android 只在 API 35 虚拟设备通过，实体 Android 仍待验。
- 代码与交接文档将同步到独立 `community-local-baseline` 并在本地提交；原工作区与快照仍是两处目录。服务器 `math-research-platform/source` 不会自动更新，也未被修改。本记录随阶段后续验收继续追加。

## 2026-11-25：小程序来源、撤下状态和公式分块

- 计划对照发现小程序来源页仍显示固定讲义并固定返回 `102#3`，整帖 Markdown 也都处于水平滚动容器。补齐 `/api/v1/sources/{id}` 实读；从问题页给来源路由附上关联楼层，返回时优先 pop 到栈内同一楼层；冷启动时替换成目标楼层。来源请求失败可重试。
- `read_model.js` 现在把 `$$...$$` 和 fenced code 分别拆成公式与代码块，普通正文允许折行；Flutter 的 `_FloorBody` 同步拆块，块级公式/代码各自在局部水平滚动视口，保留原始 LaTeX/代码文本。小程序整帖撤下显示明确状态，API 读取错误可重试。
- 修改文件：`community-mobile/miniprogram/README.md`、`utils/read_model.js`、`pages/source/index.js`、`pages/source/index.wxml`、`pages/problems/detail.js`、`pages/discussion/detail.wxml`、`app.wxss`、`test/read_model.test.js`、`test/source_page.test.js`、`test/live_consistency.test.js`、`scripts/cross_check.mjs`；Flutter `app/lib/read_path.dart`、`app/test/widget_test.dart`；网站及 App 记录见上一节文件清单。
- 最终复验：`uv run --locked pytest -q` 30 passed（1 条既有弃用警告）；在 `community-mobile/miniprogram` 设置 `COMMUNITY_LIVE=1` 和 `COMMUNITY_ORIGIN=http://127.0.0.1:8000` 后 `node --test` 18 passed、0 skipped；`node community-mobile/scripts/cross_check.mjs` 通过，增加核对来源 `source-01` 关联 Q-A；`flutter test --concurrency=1` 11 passed；`flutter analyze` 无问题。
- Flutter 组件测试测量块级公式横向视口宽度不超过设备宽度；Windows API 35 AVD `app01-poc` 重新强停并冷启动最终 APK，从首页新闻到 102#3、Q-A、`source-01`，再回原楼。UIAutomator 树显示公式单独处于约 975/1080 px 的水平滚动视口，普通正文和金额在视口外按段显示。这里仍只算 Android 虚拟设备验收。
- 最终 Android debug APK 使用仓库 `gradle-mirrors.init.gradle` 构建成功，仍在 `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，服务地址为模拟器 `http://10.0.2.2:8000`。已停止临时 8000 服务并关闭 AVD。隔离测试库 `C:\Users\31168\AppData\Local\Temp\community-l12-final-32416.sqlite` 尚留在系统临时目录：尝试删除时 Codex 自动审批策略拒绝了 `Remove-Item`，按要求没有改用其他手段删除。该文件为本轮合成夹具 SQLite。
- 本轮修改及验收文件经审查已同步至独立本地快照；随本地提交保存，不推送远端。服务器检出、正式研究库未改。

## W33 Windows 浏览器验收（2026-11-25）

- 从 C 盘共享 Node 环境运行本机全局 `chrome-devtools-mcp`，采用 isolated headless profile；未修改浏览器或 Codex 永久配置。站点为 `127.0.0.1:8000`，数据库为本轮合成测试 SQLite。
- 首页和讨论 `102#3` 在 360×800、768×900、1440×1000 CSS px 下检查。三个尺寸的页面宽度都等于视口宽；首页新闻顺序和热帖排序一致。360/768 下新闻区在上、热帖在下，1440 下左右分栏。长矩阵公式的滚动仅发生在公式框内：内容宽 1735 px，公式视口 308/703/857 px；普通段落可折行。
- 键盘检查：Tab 聚焦「跳到内容」并显示焦点框，Enter 跳到内容；继续 Tab/Enter 可从首页新闻进入新闻详情，再定位并打开讨论第 3 楼。问题档案 Q-A → 来源 `source-01` →「返回讨论第 3 楼」后，`#post-3` 在视口顶部。浏览器控制台无消息。
- 页面模板没有 `<dialog>` 或 `<script>`，当前无模态框焦点归位或依赖脚本的交互可验；表单错误和空/撤下/重复提交由网站、小程序逻辑与 Flutter 回归测试覆盖。本轮浏览器 viewport/键盘操作为人工验收，尚未建设自动化 viewport E2E。
- 1440 首页新闻的 ISO 时间曾被固定窄列拆行。模板现用 `<time datetime="完整 ISO 时间">YYYY-MM-DD</time>`。新增回归断言先在旧模板上失败，再通过。最终网站 `uv run --locked pytest -q`：30 passed，1 条既有 Starlette/httpx 弃用警告。
- 六张验收截图保存在 `community-web/docs/worklog/l12-w33/`：首页和讨论页各有 360/768/1440 版本。
- 产品/权限决定仍有一项：是否为社区工程创建私有远端 GitHub 仓库并确定协作成员；工作区不是 Git 仓库，未获决定前仅维护本地快照，不推送。
- 外部验收分别依赖：Mac/Xcode 做 iOS；真实 Android 手机与微信设备/AppID/开发者工具做移动端实机；Discourse 测试论坛、邮件投递凭据；正式域名/HTTPS、服务器部署和备份恢复窗口。生产研究库、服务器源码检出未更改。
