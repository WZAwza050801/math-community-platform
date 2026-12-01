# L87 Flutter 登录与退出回执

日期：2026-11-27；Windows、Flutter 3.50.1 / Dart 3.14.0；使用合成账号与隔离网站，没有接入正式身份或修改服务器。

## 问题与修改

- 原实现收到空的成功响应时可能清除旧会话、错误提示退出成功；登录回执缺少账号或令牌时也可能替换旧会话或触发界面类型错误。先用 `app/test/auth_receipt_test.dart` 复现：修复前两个异常回执测试失败。
- `app/lib/community_api.dart`：在更新会话前检查登录回执的令牌、账号标识及界面所需资料字段；退出要求当前网站契约的 `ok: true` 且 `accountClosed: false`。回执异常抛出可读错误并保留当前会话，原有操作序号继续保护换号后的会话。
- `app/test/auth_receipt_test.dart`、`test/private_operation_race_test.dart`：覆盖无效回执、保留旧会话、界面提示和换号时迟到退出；`test/widget_test.dart` 的合成成功回执按网站契约补全。`app/README.md` 和 `app/MAC_HANDOFF.md` 记录行为和未接入能力。

## 验收

根目录 `. .\enter-community-env.ps1`：

- `community-mobile/app` 下 `flutter analyze --no-pub`：无问题；`flutter test --concurrency=1 --reporter expanded`：126 passed，2 个联合验收用例 skipped；测试包含隔离网站的账号登录与退出。异常回执模拟和界面覆盖不等于真实身份联调。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，其中两项 Flutter 联验分别通过；核对合成账号、讨论 102#3、Q-A、来源和证据。此联合脚本并不覆盖异常登录或退出回执。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 大小 226,486,875 字节，SHA-256 `5E2A716664DA43CBB4193EA548242ABD2285C74B18F650A717A60C7DFE015BD7`。该包的地址用于 Android 模拟器访问宿主机，不适合直接在实体手机上使用。`adb devices` 未列出设备，本轮未安装或真机验收。

## 限制与交接

退出回执异常只能说明结果未确认，服务器有可能已完成操作，不能断言服务器会话仍有效。当前登录仅用合成服务，令牌保存在进程内存，重启需重新登录；系统浏览器授权、Android Keystore、iOS Keychain、真实登录和正式 HTTPS 均尚待实现或验收。微信 IDE、真机与 Mac/iOS 的限制不变。

本车道代码、测试、README、Mac 交接及本日志需逐项同步到独立本地快照；提交号见根目录 `SESSION_LANES.md`。原目录、本地快照与服务器检出不自动同步，未推送或发布。
