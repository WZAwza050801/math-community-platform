# L45 来源详情溯源

日期：2026-11-26。Windows，使用 Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0；全部验证使用隔离的合成 SQLite 数据。

## 修改

- 修复来源详情 API 将任何来源都错误地标为合成资料的问题。来源表没有说明字段时返回“来源说明未提供。”，不判断资料真实性或是否合成；演示夹具仍明确属于合成数据。
- API 保留数据库的原始 `href`，另提供经检查的 `safeHref`。网站来源页显示原地址，安全地址可打开，站内自引用不显示打开按钮，不安全地址仅显示为文本。小程序来源页可选中复制地址；Flutter 来源页显示关联问题和原地址，并提供复制按钮。
- 修改 `community-web/site_app/read_api.py`、`templates/source.html`、`tests/test_read_path.py`；`community-mobile/contracts/README.md`、`contracts/v1/demo.json`、`miniprogram/fixtures/demo.json`、`miniprogram/pages/source/index.wxml`、`miniprogram/test/source_page.test.js`、`app/assets/demo.json`、`app/lib/read_path.dart`、`app/test/widget_test.dart` 和本记录。根车道及进度总表同步记录。

## 验收

- 根目录执行 `. .\enter-community-env.ps1`。网站 `uv run --locked pytest -q`：40 passed，既有 Starlette 弃用提示。新增测试先在旧代码失败，修复后通过：自造 `https://example.test/` 来源保留原地址和 Q-B，不再误称合成；`javascript:` 地址仍可见但不会成为链接。
- 小程序 `node --test`：76 passed / 1 skipped；`community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、22 个 JavaScript 检查通过。当前结果不代表微信开发者工具完整工程编译，也未验证微信端长按复制。
- Flutter `flutter analyze` 无问题，`flutter test --concurrency=1`：44 passed / 1 skipped。新增控件测试先失败后通过，覆盖来源地址、关联问题和复制按钮可见；没有实际设备剪贴板操作回执。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；同一合成账号 user-a、讨论 102#3、来源 source-01，Q-A 在两端写入后仍为 `pending_verification`。联合用例在脚本中单独运行，常规 Flutter 和小程序测试中的联验跳过项是预期的。
- 两个独立临时库分别执行 `uv run --locked python -m site_app.export_contract`，三个夹具 SHA-256 均为 `76F8E79D2BFB0696E57F9A3948989F1588B71DCF4F86B0C3A6F3A222DB5C5129`；仅合成数据。
- 独立 Chromium 会话打开隔离网站 `source-02`，实际看到定位、原地址、正确外链和“返回问题 Q-B”，未打开外站；有既有 favicon 404。独立会话与网站进程已关闭。
- Android 构建首次因访问 Google 存储连接中断失败；按 App README 设置 `FLUTTER_STORAGE_BASE_URL=https://storage.flutter-io.cn` 和 `PUB_HOSTED_URL=https://pub.flutter-io.cn` 后，以 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle` 及模拟器 origin 参数重新构建成功。APK 为 196,951,826 字节，SHA-256 `16044E802E0FB5ABB2D391CFDE95BCFEA9987888BDF64283342547CB14543BB4`。本轮未在 AVD 或实体机安装，iOS/Mac 未验。

## 同步与限制

逐文件审查后同步至独立的 `community-local-baseline`，提交号见 L45 车道；仅本机提交。原工程、Git 快照和服务器检出均不自动同步，未推送或修改服务器及正式研究库。完整微信 IDE 编译、微信真机、实体 Android、iOS 和真实来源的授权接入均未在本轮验收。
