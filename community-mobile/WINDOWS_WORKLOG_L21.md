# L21 Windows 工作记录：跨端投稿结果恢复

日期：2026-11-26。车道：L21。环境：Windows 11、Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、微信开发者工具自带 WXML 编译器。测试只使用隔离 SQLite 与合成账号；未访问服务器检出或正式研究库。

## 实现

- 增加登录态接口 `GET /api/v1/me/submissions/{kind}/{intentId}`，支持 `topic` 和 `reply`。服务端从当前会话取得作者身份，只按作者、动作和 `intentId` 查记录，并读取主题或楼层当前状态；结果未知时返回 `{"found": false}`。命中时仅返回主题/楼层编号、状态、版本和提交编号，不返回标题、正文或请求摘要。其他账号看不到记录；响应使用 `Cache-Control: private, no-store`。
- 小程序证明和质疑草稿在提交前保留 `intentId` 与原内容。结果未知时锁定编辑；再次提交先查状态，已落库则恢复结果，未找到才用原内容和原标识重试。查询失败时保留待确认状态与草稿。`409` 也保持待确认，以便查询原记录。
- Flutter 证明恢复沿用系统恢复状态，并在待确认时先查询；确认落库后阻止重复发表，查不到时才重放原请求。引用楼层在发送前按同一账号和标识查询，解决响应丢失后的重复点击。
- 在共用契约中记录查询语义，并扩展联合验收：小程序创建的主题可由 Flutter 查询，Flutter 创建的主题可由小程序查询。
- 问题档案状态未被投稿改变；Q-A 仍为 `pending_verification`。

## 修改文件

- `community-web/site_app/writes.py`
- `community-web/tests/test_governance.py`
- `community-mobile/contracts/README.md`
- `community-mobile/miniprogram/pages/composer/index.js`
- `community-mobile/miniprogram/pages/composer/index.wxml`
- `community-mobile/miniprogram/test/submission_recovery.test.js`
- `community-mobile/app/lib/community_api.dart`
- `community-mobile/app/lib/read_path.dart`
- `community-mobile/app/test/widget_test.dart`
- `community-mobile/app/test/live_api_test.dart`
- `community-mobile/app/test/joint_acceptance_test.dart`
- `community-mobile/scripts/joint_acceptance.mjs`
- `community-mobile/WINDOWS_WORKLOG_L21.md`
- 根目录 `SESSION_LANES.md` 的 L21 行。

未修改 `community-mobile/ACCEPTANCE.md`、L13 的 README 与 Mac 交接记录；这些文件仍由 L13 范围管理。

## 验收

在项目根目录加载工具链：

```powershell
. .\enter-community-env.ps1
```

- 回归先红：`uv run pytest tests/test_governance.py -k w36 -q` 起初因接口不存在而两项失败；实现后两项通过。覆盖待审主题、审核后当前状态、回复状态、未登录、跨账号隔离、响应字段最小化、无缓存头和非法类型。
- 网站：在 `community-web` 执行 `uv run pytest -q`，**32 passed**。Starlette/httpx 有一条既有弃用警告。
- 小程序：在 `community-mobile/miniprogram` 执行 `node --test`，**30 passed、1 skipped**。新增用例覆盖主题状态命中、质疑状态未命中后沿用原标识重试、查询失败保留草稿，以及 `409` 后查询恢复。
- 小程序与网站夹具：`node community-mobile/scripts/cross_check.mjs` 返回 `ok: true`；新闻、102#3、Q-A、source-01 与热帖顺序一致。
- WXML：用本机微信开发者工具 `wcc.exe` 逐个编译小程序全部 **16 个 WXML 文件，16/16 通过**。完整开发者工具 GUI 工程编译未重新操作；用户截图所指的模板错误已在 L20 修复。
- Flutter：`flutter test --concurrency=1` 为 **16 passed、1 skipped**；跳过项由联合验收脚本运行。`flutter analyze` 输出 `No issues found!`。新增回归覆盖证明未知结果恢复、引用楼层先查回复状态、账号隔离和编辑后新标识。
- 联合验收：`node community-mobile/scripts/joint_acceptance.mjs` 返回 `ok: true`。网站、小程序、Flutter 均为 `user-a`；小程序主题 117、Flutter 主题 118 可跨客户端查询；同库、重复提交、热帖 10 条、102#3、Q-A、source-01 均核对通过，Q-A 保持 `pending_verification`。
- 依赖：`flutter pub get --enforce-lockfile` 通过。`pubspec.lock` SHA-256 与独立基线相同：`2060DA422F76E8D10B703A9B8FB71E2A62172721AA976FC3821C935FB4CF8D56`；`uv.lock` 也与基线一致。
- Android：标准 `flutter build apk --debug` 因本机到 `storage.googleapis.com` 的 TLS 握手被远端中断而失败。按项目 README 设置 Flutter/Pub 镜像并使用 `android/gradle-mirrors.init.gradle` 后，Gradle **BUILD SUCCESSFUL**。APK 为 `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，**182,599,565 字节**，SHA-256：`7535C4DDAE4D58BE575BEDF57F1F733243EFF666D04C49DB05EB4838E9222F42`，构建地址为模拟器可访问的 `http://10.0.2.2:8000`。
- Android 35 AVD `app01-poc` 安装该 APK 并启动成功，进程检查通过；验后已关闭 AVD。没有连接实体 Android 手机。

## 限制与后续

- 小程序证明与质疑、Flutter 证明与引用楼层已覆盖未知结果查询；小程序「修订退回稿」尚未接入状态查询，当前继续依赖服务端同标识幂等重放。
- 微信开发者工具仍使用 `touristappid`。本轮确认 WXML 编译器覆盖 16 个页面，但没有复验 IDE 模拟器、真机登录或真实分享；完整 GUI 工程编译仍属 L13 验收。
- Android 仅完成 AVD 安装启动和自动化用例，没有实体设备验收；iOS/Mac、微信正式 AppID、论坛/邮件凭据、真实部署和生产研究库均未涉及。

## 同步

- `community-local-baseline` 是独立 Git 快照。L21 文件按文件哈希同步并仅在本机提交，不推送；根目录 `SESSION_LANES.md` 不属于该快照。
- 本轮代码与工作记录是否同步、对应的本地提交号由根目录 `SESSION_LANES.md` 的 L21 行记录。
- 未修改服务器 `math-research-platform/source`、正式研究库或任何远端仓库。`community-web/uv.lock`、`community-mobile/app/pubspec.lock` 未改。
