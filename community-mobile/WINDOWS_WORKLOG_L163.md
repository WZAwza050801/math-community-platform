# L163：三端申诉状态中文显示（2026-11-28）

## 修改内容

- L162 Android 实际截图中，风评条目将后台值 `open` 原样显示给用户；网页及微信同样显示大多数内部状态值。本轮按后端真实状态统一界面文字：`none` 未提交、`open` 待复核、`upheld` 已维持原决定、`reversed` 已撤销原决定、`adjusted` 已调整扣分；未知或缺失值为“状态待核对”。不更改接口、存储值、申诉入口、是否可发表或风评计算。
- 修改 `community-web/site_app/templates/reputation.html` 和 `tests/test_html_flow.py`；微信 `miniprogram/pages/me/index.{js,wxml}` 和 `test/me_session.test.js`；Flutter `app/lib/read_path.dart` 和 `app/test/widget_test.dart`。更新三端 README、`contracts/README.md`、`app/MAC_HANDOFF.md`、`ACCEPTANCE.md`、项目进度和本日志。

## 测试与实际走查

- Windows，根目录 `. .\enter-community-env.ps1`；Python 3.12 / uv.lock、Node 22、Flutter 3.50.1 / pubspec.lock。所有走查均使用临时 SQLite 与合成账号，`127.0.0.1:18963` 独立站由本轮启动并已关闭，原 8996/8999 演示与数据未改。
- 网站 `uv run --locked pytest -q`：248 passed、1 条依赖弃用警告。随后扩充真实举报—申诉—独立站务撤销流程中的状态断言，最终 `uv run --locked pytest -q tests/test_html_flow.py -k 'staff_moderation_ui_report_and_independent_appeal or reputation_displays_appeal_states_without_guessing'`：2 passed。两项覆盖已知、未知、空状态、申诉表单边界与复核分值，未改变 API 状态。
- 独立浏览器新会话与 Android 35 `app01-poc -read-only -no-window` 使用同一合成账号、同一条关联 102#2 的待复核决定，实际分别显示“申诉 待复核”；截图 `acceptance/L163/website-appeal-pending.png`、`android-appeal-pending.png`。浏览器无页面脚本异常；Android 隔离叠加层核对归属后关闭。其它状态通过三端自动测试覆盖，并非所有状态均完成 GUI 走查。
- 小程序 `node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js`：375 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。微信开发工具游客工程在 8996 实际重新编译，进程替换且读到 2 条新闻；检查因捕获 8 条微信 `SdkReport` 连接关闭而非零退出，可能含历史和重复。未执行微信申诉页面 GUI、微信真机或正式 AppID 验收。
- Flutter `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：268 passed、2 跳过；分析后仅调整了新增测试的括号格式，最终同一状态显示专项 1 passed，`flutter --no-version-check analyze --no-pub` 无问题。Android `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8996` 成功，`app/build/app/outputs/flutter-apk/app-demo-8996-l163-debug.apk` SHA-256 `4AC8E9F1CCAB664D25789A086EEF21F35AD0BC57217C417007B7681FFAACF669`；只供模拟器连接本机，未安装该 8996 包。指向临时隔离站的同源码包已在上述模拟器实际验收，原 `app-debug.apk` 恢复并校验。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验通过；同账号、Q-A、102#3、来源以及申诉调整值跨端读取一致，问题仍按证据保留待核验状态。这是接口级核对，不代表微信申诉 GUI 已验。

## 限制与版本

- 微信申诉页面与真机、Android 实体机、Mac/iOS、真实论坛与邮件、正式凭据和部署分别待条件；未知状态只提示核对，不决定处置结果。现有 8996/8999 服务未重启，早于 L156–L161 的后台代码尚未加载，保存用户工作后再处理。
- 原工程、`community-local-baseline` 和服务器检出彼此独立；本轮相关代码、测试、截图与记录逐项核对后同步独立本地快照，APK 和临时数据不纳入；未推送或发布。快照号见根目录车道登记。
