# L90 Flutter 通知确认与打开

日期：2026-11-27；Windows、Flutter 3.50.1 / Dart 3.14.0；仅用合成账号、临时数据和隔离网站，未修改服务器或正式数据。

## 问题与修改

- 修复前专项复现：服务端返回空回执、错误通知编号或 `read: false` 时，App 仍会打开讨论；这三项测试均失败。
- `app/lib/read_path.dart`：仅处理当前列表中的有效通知；成功回执必须确认相同编号且已读，才更新列表并打开有效楼层。请求失败或回执异常保留未读状态并提示重试；重复点击不重复发请求，旧列表结果不能覆盖刚确认的已读状态。无目标或目标无效只标记已读，不跳转。
- `app/lib/community_api.dart`：通知编号在请求路径中编码。`app/test/notification_receipt_test.dart` 覆盖异常回执、断网、重复点击、迟到列表及目标；`private_operation_race_test.dart`、`widget_test.dart` 的通知夹具补齐当前列表字段，继续验证换号和切服务；`live_api_test.dart` 在隔离网站核对已读回执及重复调用。
- `app/README.md` 和 `app/MAC_HANDOFF.md` 记录行为及设备待验。未提交的举报说明仍不会自动保存，不在本次修复中。

## 验收

根目录 `. .\enter-community-env.ps1`：

- `community-mobile/app` 下 `flutter analyze --no-pub`：无问题；`flutter test --no-pub --concurrency=1 --reporter expanded`：144 passed、2 项联合验收 skipped。通知专项 8 passed；隔离网站测试 3 passed。完整回归第一次因现有测试新增夹具缺少通知正文失败，中止后补齐夹具并重新完整通过。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验分别通过。该脚本覆盖账号与阅读、投稿和证据，不覆盖本次通知异常回执；后者由组件测试覆盖，网站重复已读由隔离站测试覆盖。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 226,492,113 字节，SHA-256 `E02A302E30C60AFE6532BC748152CB571C1CCF888FDC95E96216CD47A0D97AE0`。`adb devices` 没有设备；该包配置为模拟器访问宿主机，未安装或真机验收。

## 限制与交接

真实论坛可能有不同的通知回执规则，须在接入后核验；微信 IDE、Android 实体机、Mac/iOS、真实身份与弱网设备行为仍待验。账号失效时未提交的举报输入尚无自动保存。

本车道源码、测试、README、Mac 交接及本日志须逐项同步至独立本地 Git 快照；提交号见根目录 `SESSION_LANES.md`。原目录、快照与服务器检出不自动同步，未推送或发布。
