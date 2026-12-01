# 跨端首版验收回执（L9）

> **2026-11-28 L168：**微信小程序接入本人楼层更正、预览、草稿与断网回执恢复；微信开发工具在隔离站实际点击提交，网站读取同一楼的更正，工具恢复游客首页。统计网络错误、真实手机、预审界面及 Flutter 提交入口仍待验/实现。见 `WINDOWS_WORKLOG_L168.md`。

> **2026-11-28 L167：**网站作者更正按预审配置即时公开或先审核，保留旧版本、通知档案编辑，并显示更正次数；隔离网页实测作者提交、访客原文、站务通过和访客更正。微信与 Flutter 仅阅读提示，本轮提交入口和真机待验。详见 `WINDOWS_WORKLOG_L167.md`。

> **2026-11-28 L166：**档案记录站内楼层证据版本；版本变化或无法核对时，总体结论回到待核验，三端显示原因。隔离网页已实测状态与回原楼；移动端界面自动测试通过，真机和微信实际问题页待验。详情见 `WINDOWS_WORKLOG_L166.md`。

> **2026-11-28 L165：**新引用记录原楼版本；来源版本变化或旧引用无法核对时隐藏摘录，并在原楼仍公开时保留返回链接。隔离浏览器和微信开发工具分别实际走查，详情见 `WINDOWS_WORKLOG_L165.md`。现有 8995 服务尚未重启，新保护未在该服务生效。

> **2026-11-28 L164 当前演示：**访问 `http://127.0.0.1:8995`，微信开发者工具游客项目现已连接 8995；网站、微信模拟器和 Android 35 模拟器均打开合成主题 117 第 1 楼。新服务加载 L163 最新后台，与旧演示独立；统计请求网络错误、微信与 Android 真机和 iOS 待验。见 `WINDOWS_WORKLOG_L164.md`。

> **2026-11-28 L163：**三端本人风评统一中文申诉状态，未知值明确待核对。网站与 Android 35 只读模拟器在同一隔离合成账号和处理决定中显示“待复核”；小程序逻辑和模板编译通过，但微信申诉 GUI 与真机待验。详情见 `WINDOWS_WORKLOG_L163.md`。

> **2026-11-28 L162：**修复微信和 Flutter 申诉提示远离表单；Android 35 只读模拟器在独立合成站核验重复申诉、理由保留和唯一申诉记录，截图见 `acceptance/L162/android-duplicate-appeal.png`。微信游客项目重新编译并读首页；申诉 GUI 因自动登录后跳转未完成而未验，统计请求仍有连接错误。现有用户演示为 8996，服务进程尚未加载 L156–L161 新后端，需在保全用户数据后重启。详细结果见 `WINDOWS_WORKLOG_L162.md`。

> **当前入口（2026-11-28，L145）：**下方 L9 和各轮记录均是历史回执。Windows 已安装开发者工具 Nightly 2.01.2601082，游客项目已编译并实测部分页面；仍未验正式 AppID、微信真机及完整人工旅程。当前代码演示站为 `http://localhost:8999`；未启动时双击 `../community-web/start-demo-8999.cmd`。微信开发工具的“我的 → 本机演示连接”当前选择 8999。网站和小程序共用该端口的本机合成数据库，不与 8000 或 8998 同步。L145 修复首页返回和数据来源切换的过期内容，并在工具中实测合成失败与重试，编译日志仍有统计请求网络错误，见 `WINDOWS_WORKLOG_L145.md`。阅读和返回楼层见 L144；Android 模拟器的专题与搜索回顶及进程恢复分别见 L143、L142。

联合验收脚本使用已恢复的 Flutter 依赖，不在运行中联网检查 SDK 版本或自动执行 `pub get`；首次运行前按 `app/README.md` 恢复锁定依赖。
>
> 代码原目录是 `community-web/`、`community-mobile/`；`community-local-baseline/` 是独立本地 Git 快照，服务器是另一份独立检出，三者不自动同步。Mac/iOS、实体 Android、微信真机、真实论坛与邮件及正式服务仍需分别具备条件并验收；这些历史回执不代表正式部署或发布。

日期：2026-11-25。环境：本机 Windows。身份后端：`local-demo`（非 Discourse）。

## 交付物

| 端 | 目录 | 启动 |
| --- | --- | --- |
| 网站 | `community-web/` | `uv sync` → `uv run uvicorn site_app.main:app --host 127.0.0.1 --port 8000`（`DEMO_FIXTURES=1`） |
| 小程序 | `community-mobile/miniprogram/` | 微信开发者工具导入本目录；接口默认 `http://127.0.0.1:8000` |
| App | `community-mobile/app/` | `flutter test`；`flutter run -d windows` 或 `flutter build apk --debug` |
| 共用夹具 | `community-mobile/contracts/v1/demo.json` | App 打包副本在 `app/assets/demo.json` |

Mac / iOS：见 `app/MAC_HANDOFF.md`。

## 已在隔离环境核过

- 网站：`uv run pytest -q` 29 passed；浏览器阅读路径、登录、资料/通知、赞同、屏蔽/注销、新闻与档案编辑、W08 批次。
- 小程序：`node --test`（含 `participate.test.js`）同一账号 / Q-A / 102#3；页面含赞同入口。未装微信开发者工具，未真机。
- App：`flutter test --concurrency=1` 6 passed；首页可改读 `/api/v1/home`，讨论可改读网站楼层；debug APK：`app/build/app/outputs/flutter-apk/app-debug.apk`。Android SDK 本机已通。无真机 USB 验收记录。

## 明确缺口

- 微信开发者工具：本机 `winget install Tencent.WeixinDevTools` 已下载安装包，但安装被取消（`0x800704c7`，多为 UAC/用户取消）。需本机手动装完，并提供 AppID 后才能工具走查。
- Mac·Xcode·iOS、Discourse 测试论坛、真实邮件、商店提交、公开发布、真机装 APK 联调。

## 2026-11-25 01:15 补充

- `node community-mobile/scripts/cross_check.mjs` 对 `http://127.0.0.1:8000`：热帖序、102#3、Q-A、搜索「数论」与夹具一致。
- App 搜索在有 API 时改读 `/api/v1/search`。widget / 小程序相关测试通过。

## 2026-11-25 L12 Windows 接手续验

用户确认 L9 已停止后，Codex 接手 `community-web/` 与 `community-mobile/`。代码仍在这两个原工作目录；独立本地 Git 快照和服务器检出不会自动更新。

- 网站新增公开来源接口 `GET /api/v1/sources/{source_id}`，按来源 ID 返回标题、定位、关联问题和来源说明；未知来源返回 404。回归测试在 `tests/test_read_path.py`。
- Flutter 新闻详情、专题目录/详情、讨论楼层、问题档案和来源均读取网站 API；错误及撤下状态不再显示过期夹具，讨论中的引用/赞同/举报仅对当前可见楼层提供。问题日期精度与核验状态按服务端事件展示。问题页可返回已打开的原楼层而不重复请求。
- 网站 `uv run --locked pytest -q`：30 passed。小程序 `node --test`：12 passed、1 skipped；设置 `COMMUNITY_LIVE=1` 并连接本机网站后 13 passed、0 skipped。`node scripts/cross_check.mjs` 核对热帖 102/101/103/104/105/106/107/108/109/110、102#3、Q-A 待核验状态和「数论」搜索首项。
- Flutter `flutter test --concurrency=1`：11 passed；`flutter analyze`：No issues found。Android API 35 虚拟设备 `app01-poc` 已启动，debug APK 安装成功；实机 UI 从新闻走到 102#3、Q-A、`source-01` 并返回原楼，API 读取成功。此为虚拟设备实测，仍没有实体 Android 手机验收。
- 本轮 Android 模拟器 APK 使用 `COMMUNITY_ORIGIN=http://10.0.2.2:8000`，位于 `app/build/app/outputs/flutter-apk/app-debug.apk`。项目默认 8000 端口的测试网站可按本文件首页命令启动；模拟器 API 地址是宿主机别名，真机需使用电脑局域网地址。
- 测试使用 `SITE_ENV=test`、合成夹具和系统临时 SQLite。网站 Starlette 有一条 `httpx` 用法弃用警告；Gradle 对 `applicationVariants`、Kotlin 插件等有弃用警告，但构建成功。
- 未完成：微信开发者工具/AppID/微信真机；Discourse 与真实邮件；Mac/Xcode/iOS；实体 Android 设备、正式域名/HTTPS 和发布。当前 Flutter 仍没有所有写作/账号页面的原生联调覆盖；已有隔离接口与 widget 测试不能替代平台实测。

## 2026-11-25 L12 联合验收补充：来源与公式

- 小程序来源页接入 `GET /api/v1/sources/{id}`，从问题打开来源后可直接回栈内同一楼层；若楼层不在返回栈，冷启动时替换来源页为目标楼层。新增来源 API、路由参数和返回栈测试。
- 小程序与 Flutter 将 `$$...$$` 块级公式和 fenced code 拆开显示，横向滚动限制在公式/代码块内，普通正文可以换行。Flutter widget 检查 `formula-block-0` 视口不超过模拟器视口宽度；小程序 Node 检查公式、代码块解析和状态。
- 追加后实站 Node 全量 `node --test`：18 passed、0 skipped；Flutter `flutter test --concurrency=1`：11 passed；`flutter analyze`：No issues found；网站 `uv run --locked pytest -q`：30 passed、1 条既有 Starlette/httpx 弃用警告。
- 小程序与 Flutter 将 `$$...$$` 块级公式和 fenced code 拆成独立局部横向滚动区，普通正文按段落换行。Flutter widget 检查 `formula-block-0` 视口不超过设备宽；小程序 Node 检查公式/代码分块。微信页面布局仍待开发者工具验收。
- 最终代码重新构建 Android debug APK 并在 API 35 AVD 强停后冷启动；UIAutomator 观察到首页新闻 → 102#3 → Q-A → source-01 → 原楼。公式水平滚动区为屏幕内局部视口，设备宽 1080 px、公式视口约 975 px。APK 使用模拟器地址 `10.0.2.2:8000`；真实 Android 手机待验。
- 网站 W33 已补验首页和讨论 102#3 的 360/768/1440 视口、长公式局部横滚、首页到楼层的 Tab/Enter 路径，以及 Q-A → 来源 → 原楼返回；截图见 `community-web/docs/worklog/l12-w33/`。当前模板无 `<dialog>` 或 `<script>`，模态框焦点归位不适用；本轮是人工 DevTools 验收，尚无自动 viewport E2E。

## 后续验收与负责人决定

- **Mac/iOS：**需 Mac、Xcode、签名与 iOS 设备/模拟器。
- **真机：**需一台实体 Android 手机和微信 iOS/Android 设备；目前只有 Android API 35 AVD。
- **平台凭据：**需微信 AppID/开发者工具、Discourse 测试论坛及邮件测试投递权限。
- **服务器：**正式域名/HTTPS、服务器部署和备份恢复尚未执行；本阶段没有更改服务器检出或正式研究库。
- **产品/权限决定：**确认是否建立私有 GitHub 社区仓库及其成员权限。当前根目录不是 Git 仓库，本地快照仅本机提交，未推送。
- **Windows 浏览器验收：**主要阅读布局与键盘目标已手动核验，控制台无消息；后续若加入模态框或脚本交互，再验焦点归位和关闭脚本行为。自动 viewport E2E 未建立。

## 2026-11-25 L13 微信开发者工具进度

- Windows 已安装并启动微信开发者工具 v2.01.2601082。工程的 `project.config.json` 使用 `touristappid`；正式 AppID 是否已生成或可用尚未从后台确认，首轮导入和 GUI 编译尚未验收。
- 网站使用临时 SQLite `math-community-mini-devtools-20261125.sqlite`，`SITE_ENV=dev`、`DEMO_FIXTURES=1`，只监听 `127.0.0.1:8000`。`GET /health/live` 返回 `live`，`GET /api/v1/home` 返回 2 条新闻和 10 条热帖。
- Node 22.23.2 下设置 `COMMUNITY_LIVE=1`、`COMMUNITY_ORIGIN=http://127.0.0.1:8000` 后运行 `node --test`：18 passed、0 failed、0 skipped。运行 `node community-mobile/scripts/cross_check.mjs`：`ok: true`；热帖顺序、102#3、Q-A 待核验状态、`source-01` 关联及搜索首项与合成网站一致。
- DevTools CLI 的 `islogin` 不能读取状态，因为 IDE 服务端口关闭；工具提示需在设置中手动启用，本轮未启用。GUI 本地模拟器仍可继续验收。
- 同轮回归：网站 `uv run --locked pytest -q` 为 30 passed、1 条既有 Starlette/httpx 弃用警告；Flutter `flutter test --concurrency=1` 为 11 passed，`flutter analyze` 无问题。
- Android debug：标准 Flutter 构建因 Google Maven TLS 握手失败。补齐 README 指定的 `FLUTTER_STORAGE_BASE_URL` 与 `PUB_HOSTED_URL` 后，`flutter pub get --enforce-lockfile` 成功；使用 `gradle-mirrors.init.gradle` 构建成功，退出码 0，产物 `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`（182,581,392 字节）。`pubspec.lock` 与独立基线 SHA-256 相同。`adb devices` 当前没有连接设备，本轮未新增设备验收。
- 待验：开发者工具导入 `community-mobile/miniprogram/`、编译及新闻→102#3→Q-A→source-01→原楼路径；微信真机、分享、正式 AppID 与网络域名另行记录。L13 的验收记录和小程序 README 已同步到独立 `community-local-baseline` 并作本地提交；服务器检出未修改。

### 2026-11-26 复验增补

- 网站：`uv run --locked pytest -q`，30 passed，1 条 Starlette/httpx 弃用警告；小程序实站 `node --test` 18 passed，跨端 `cross_check.mjs` 返回 `ok: true`；Flutter 测试 11 passed，`flutter analyze` 无问题。
- Android 35 AVD `app01-poc` 安装最新 APK 成功，实测新闻 → 讨论 102#3 → 问题 Q-A（状态待核验）→ 来源 `source-01` → 返回原楼。对应 API 请求均为 HTTP 200；1080 px 屏上的公式独立横滚视口宽 975 px。模拟器验收后已关闭。
- 最新 APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，182,580,750 字节，SHA-256 `F552AD1240C316536D9572B633B524430669572734E9D355575102903C31DE91`，构建时设置 `COMMUNITY_ORIGIN=http://10.0.2.2:8000`。标准 Flutter CLI 构建仍受 Google Maven TLS 握手影响，使用项目 Gradle 镜像脚本及 `-Pdart-defines` 后构建成功。没有实体 Android 手机连接；微信工具导入和编译仍待验。

### 2026-11-26 当前工作区复核

- 网站 `uv run --locked pytest -q`：30 passed，1 条既有 Starlette/httpx 弃用警告；L14 专项测试另为 11 passed，负载报告见 `community-web/ops/performance.md`。
- 小程序 Node 22.23.2 实站 `node --test`：21 passed、0 failed、0 skipped；新增静态检查确认 16 个 `app.json` 路由的 JS/JSON/WXML 文件存在，工程 JSON 可解析，JS 可解析。`node community-mobile/scripts/cross_check.mjs` 返回 `ok: true`，核对首页热帖顺序、102#3、Q-A、`source-01` 与搜索。参与流程测试自行启动隔离网站和临时 SQLite；实站一致性用例只读取对象并用演示账号登录。静态检查不替代微信开发者工具编译。
- Flutter `flutter test --concurrency=1`：11 passed；`flutter analyze`：No issues found。
- Android 在 `community-mobile/app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`，`BUILD SUCCESSFUL`。当前 APK 为 182,580,750 字节，SHA-256 `F552AD1240C316536D9572B633B524430669572734E9D355575102903C31DE91`；使用模拟器 API origin `http://10.0.2.2:8000`。`adb devices -l` 无连接设备；此前 Android 35 AVD 路径记录是虚拟设备验收，不是实体手机验收。
- 微信开发者工具进程在本机运行。`cli.bat islogin` 再次提示 IDE Service Port 关闭并等待手动确认；本轮取消查询，没有开启端口。用户已填基本信息，但提交结果与正式 AppID 尚未确认；工程导入、GUI 编译与页面路径仍待验。

### 2026-11-26 后续复跑

- 网站测试 30 passed，1 条既有弃用警告；小程序实站 Node 测试 21 passed、0 skipped，`cross_check.mjs` 返回 `ok: true`；Flutter 测试 11 passed、`flutter analyze` 无问题。
- Android 使用项目 Gradle 镜像脚本构建，`BUILD SUCCESSFUL`。APK 为 182,580,750 字节，SHA-256 `F552AD1240C316536D9572B633B524430669572734E9D355575102903C31DE91`，配置 `http://10.0.2.2:8000`。`adb devices -l` 当前没有连接设备；此前 Android 35 AVD 验收仅是模拟器验收。
- 本机微信开发者工具进程仍在，但当前标题窗口显示“下载进度提示”，未观察到项目编辑窗口；因此尚未导入、编译或走查小程序。基本信息提交状态和正式 AppID 未确认。手动 GUI 导入不需要启用 IDE Service Port。

### 2026-11-26 L15 同库跨端联合验收

- 执行 `. .\enter-community-env.ps1` 后运行 `node .\community-mobile\scripts\joint_acceptance.mjs`，在隔离 loopback 网站和临时 SQLite 上通过：网站 Cookie、小程序客户端、Flutter 客户端都解析为同一演示 UID `user-a`；网页热帖、102#3 → Q-A → `source-01` 关联通过。
- 小程序新建主题后 Flutter 读回；Flutter 新建主题后小程序与网站“我的发表”读回。主题 ID 分别为 117、118，重复提交保持幂等；Q-A 状态仍为 `pending_verification`。临时服务与数据库在脚本结束后清理。
- Flutter 常规测试 11 passed、1 个联合用例按设计单独运行；`flutter analyze` 无问题。联合 Flutter 用例由上述脚本通过。详见 `community-mobile/WINDOWS_WORKLOG_L15.md`。
- 本验收只覆盖本机合成数据和客户端/API 共享数据库路径，不代表微信开发者工具 GUI 编译、真机微信或正式平台账号验收。脚本与回执此前已同步至本地快照 `1f63473`；本次总验收页同步后再登记新的快照提交。未推送 GitHub，服务器检出未改。

### 2026-11-26 L16 Flutter 证明发表幂等性

- Flutter「我的」页不再让独立证明共用固定 `intentId`。提交中锁定输入和重复按钮；错误后保留标识供同稿重试；提交成功后重复点击不再发请求，编辑标题或正文后才开始新提交并换新标识。
- widget 测试覆盖延迟失败后的同标识重试、提交中的输入锁定、成功后重复点击，以及编辑新证明后标识变化。先在旧行为上复现失败，修复后通过。
- Flutter 全量测试 12 passed、1 个由 L15 联验脚本单独运行的用例 skipped；`flutter analyze` 无问题。Android debug `assembleDebug` 成功；API 35 AVD 安装启动最新 APK，UIAutomator 看到首页、新闻、热帖和四个导航入口。实体 Android 手机未连接。
- APK SHA-256 `9DCB2227076B938BFE2525E18E3F57DF732A27FA898E3018B4A2FF30DED401AD`。完整命令和限制见 `community-mobile/WINDOWS_WORKLOG_L16.md`。源码、widget 测试和 L16 回执已同步至本地快照提交 `935a957`；GitHub 未推送，服务器检出未改。

## 2026-11-26 L17 小程序路由闭合与公开分享

- 路由闭合测试先在旧实现上失败，定位到专题、新闻、问题、搜索、来源及投稿跳转中的无效 `/index` 后缀；修复为 `app.json` 注册路径。新增静态闭合测试和公开分享路径/安全 ID/冷启动回退/撤下楼层标题测试。
- Node 22.23.2，连接本机合成网站后 `node --test`：25 passed、0 failed、0 skipped；`cross_check.mjs` 返回 `ok: true`，核对热帖排序、102#3、Q-A `pending_verification`、`source-01` 与搜索首项。
- 重跑 `node .\community-mobile\scripts\joint_acceptance.mjs`：`ok: true`。网站 Cookie、小程序、Flutter 的演示 UID 均为 `user-a`；热帖 10 条、102#3 → Q-A（`pending_verification`）→ `source-01` 一致；小程序主题 117 经 Flutter 读回，Flutter 主题 118 经小程序和网站读回，确认同一临时 SQLite。测试结束后本机演示站 `/health/live` 仍为 `live`。
- 同轮回归：网站 30 passed，1 条既有 Starlette/httpx 弃用警告；Flutter 12 passed、1 个同库联合测试按设计跳过；`flutter analyze` 无问题。
- Android debug 在 `app/android` 使用 Gradle 镜像脚本及 `COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功构建。APK 182,582,994 字节，SHA-256 `3B60954A2A3471BF34D5B91B14737ABEAD8A5E05BA5EE642C82CD0792C41FE3D`。Android 35 AVD 安装启动，UIAutomator 观察到首页合成新闻、十大热帖和四个导航入口；没有实体 Android 手机。
- 微信开发者工具 Nightly v2.01.2601082 CLI 登录状态为 true，工程已打开；项目安全提示要求本机确认“信任并运行”，因此未取得模拟器 GUI 编译通过回执。本轮未上传体验版。真实微信分享仍需设备验收。
- 与现有 `community-mobile/miniprogram/README.md` 的 Service Port 说明有差异：README 写 CLI 操作前需手动开启；本轮 v2.01.2601082 的 `cli open` / `islogin` 实测在 IDE 端口关闭时自动启动仅监听 `127.0.0.1` 的服务。该 README 位于仍标记进行中的 L13 写入范围内，本轮未改；建议由 L13 收口时核对更新。
- L17 源码、夹具、测试和工作日志已同步 `community-local-baseline`，代码与工作日志提交 `8bab143`。本验收页通过后续文档提交记录。未推送 GitHub，服务器检出未改。详细命令和限制见 `community-mobile/WINDOWS_WORKLOG_L17.md`。
## 2026-11-26 L18 Android D03 与共用阅读链 AVD 复验

- Android 35 AVD `app01-poc` 安装并启动最新 Flutter debug APK。搜索输入框聚焦时 `mInputShown=true`；第一次系统返回后为 `false` 且搜索页仍在；第二次返回才回首页，D03 的键盘/页面返回顺序通过。
- 运行时走通合成新闻 → 102#3 → Q-A（仍为 `pending_verification`）→ `source-01` → 回 Q-A → 返回原讨论第 3 楼。UIAutomator 再次读到第 3 楼、关联问题和原讨论标题。
- 长块公式局部滚动区域宽 975 px，小于 AVD 1080 px 屏幕宽；金额 `$100`、代码 `card_uid` 与正文可读。
- APK 为 182,582,994 字节，SHA-256 `3B60954A2A3471BF34D5B91B14737ABEAD8A5E05BA5EE642C82CD0792C41FE3D`，使用 `COMMUNITY_ORIGIN=http://10.0.2.2:8000`。详见 `community-mobile/WINDOWS_WORKLOG_L18.md`。
- AVD 验收后已关闭；无实体 Android 手机，厂商键盘/导航、TalkBack、进程回收和签名链接仍待真机或平台条件。

# L146（2026-11-28）

Flutter 主题发表不再默认挂到演示问题，关联编号可选；旧草稿和待确认提交保持旧关联。完整 Flutter 测试 257 passed、2 项联合验收另跑通过，analyze 与 Android debug 构建成功。实体机、iOS 和本轮模拟器操作待验；新问题自动编目不在本次功能内。详见 `WINDOWS_WORKLOG_L146.md`。

## L147（2026-11-28）

网站与微信入口说明可发表新问题、证明或讨论；网站隔离表单验证新问题不自动建档，网站 217 passed，小程序 360 passed/1 skipped。微信工具当前位于讨论页，本轮受保护预检未执行真实编译；GUI 与独立主题类型待验或待实现。详见 `WINDOWS_WORKLOG_L147.md`。

## L148（2026-11-28）

网站新主题表单不再预填示例问题；隔离数据库验证默认无关联、显式关联、校验失败保留草稿，网站 218 passed，跨端联合验收通过。8999 现有网站进程未重启；详见 `WINDOWS_WORKLOG_L148.md`。

## L149（2026-11-28）

共用主题接口支持可选的讨论、证明尝试和新问题类型；旧主题保持未标注，审核前后可见性、升级和重复提交已测。网站 223 passed，跨端联合验收通过；三端页面选择与展示尚未接入。详见 `WINDOWS_WORKLOG_L149.md`。

## L150（2026-11-28）

网站接入主题类型选择与显示，表单出错保留选择；旧网站进程加载新模板时隐藏选择并提示重启。网站 225 passed，隔离跨端旧客户端联验通过；微信和 Flutter 的类型选择、展示与跨端分类联验待做。详见 `WINDOWS_WORKLOG_L150.md`。

## L151（2026-11-28）

微信可选择主题类型，提交前核查服务能力并核对类型回执，旧草稿重试保持原请求；小程序 366 passed/1 skipped，网站 226 passed，隔离联合验收确认小程序提交类型可由网站和 Flutter 接口读取。微信工具实际编译后主页可读，但统计请求连接关闭；类型页面点击、微信类型显示及 Flutter 类型选择待验或待实现。详见 `WINDOWS_WORKLOG_L151.md`。

## L152（2026-11-28）

小程序专题、讨论详情和本人发表显示主题类型；旧记录不猜测，错误或撤下时清除旧标签。小程序 368 passed/1 skipped，隔离跨端联合验收通过；微信工具实际编译和首页读取成功，统计请求仍连接关闭，类型页 GUI 与真机待验。详见 `WINDOWS_WORKLOG_L152.md`。

## L153（2026-11-28）

Flutter 发主题支持选择和保存类型、检查服务能力和回执，保留旧待确认请求；Flutter 260 passed、2 项联合验收另跑通过，analyze 和 Android debug 构建通过。类型阅读显示、实体 Android、iOS 与本轮模拟器操作待验。详见 `WINDOWS_WORKLOG_L153.md`。

## L154（2026-11-28）

Flutter 专题、讨论与本人发表显示类型；撤下后不保留旧标签，未知类型不推测。Flutter 262 passed、2 项联合验收另跑通过，analyze 和 Android debug 构建通过；本轮未作设备 UI 验收。详见 `WINDOWS_WORKLOG_L154.md`。

## L155（2026-11-28）

启动独立 8996 最新代码演示并保留 8999；合成新问题 117 重复提交只产生一项，审核公开后网站 HTML、微信模拟器和 Android 35 只读模拟器显示同一主题与“新问题”。微信开发者工具已切换 8996；受保护重编译读取首页，仍采集到微信统计请求连接关闭。详见 `WINDOWS_WORKLOG_L155.md`。

## L156（2026-11-28）

独立 Chrome 和临时合成站实际走查新问题表单、公式预览、待审、站务查看正文及公式、审核公开和公开详情。修复提交提示与审核页无法查看正文；待审图片的授权和审核操作的会话校验由测试覆盖。网页全量及跨端接口结果详见 `WINDOWS_WORKLOG_L156.md`。

## L157（2026-11-28）

修复首楼缺失、撤下、空白或作者不一致时仍可审核的缺陷；事务内拒绝操作，站务页面显示不可用提示。独立 Chrome、临时合成站及跨端联验结果见 `WINDOWS_WORKLOG_L157.md`。

## L158（2026-11-28）

退回稿修订加入浏览器会话保护和旧服务兼容；隔离浏览器实际换号后确认拒绝提交并保留公式正文，换回原账号可重投。网站测试和跨端联验详见 `WINDOWS_WORKLOG_L158.md`。

## L159（2026-11-28）

举报表单和 Cookie 接口加入会话保护；隔离浏览器实际换号后拒绝旧表单并保留说明、理由及楼层，换回原账号提交仅产生一条合成举报。测试和限制见 `WINDOWS_WORKLOG_L159.md`。

## L160（2026-11-28）

屏蔽和解除增加网页会话校验及名单不缓存；隔离浏览器实际验证换号后旧按钮拒绝操作、另一账号名单不变，以及原账号正常解除。测试和限制见 `WINDOWS_WORKLOG_L160.md`。

## L161（2026-11-28）

网页申诉增加会话校验，三端区分新申诉、已有申诉及未确认回执，保留未送达理由；隔离浏览器实测换号与重复申诉，移动端通过逻辑及 Flutter widget 测试。构建与限制详见 `WINDOWS_WORKLOG_L161.md`。
