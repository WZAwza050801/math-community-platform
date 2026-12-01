# L28 Flutter 引用回复编辑

日期：2026-11-26。环境：Windows、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；仅使用隔离 SQLite 和合成账号。

## 实现

- 修复讨论楼层的“提出质疑”直接发送固定示例的行为。现在打开编辑器，展示实际楼层的前 80 个字符作为引用，用户填写回复正文并主动提交；空回复不发送。
- 每次独立回复生成新的 `intentId`。响应未知时锁定输入，再次操作先查询结果；命中后不重复写入，未命中才重放原请求。明确的客户端错误可解锁输入；待确认期间再次点引用入口不会清空原文。
- 回复正文、摘录、账号和待确认状态使用 Flutter 系统恢复属性；账号不匹配时不显示或提交草稿。此机制不保证强停、卸载或系统未保存恢复状态后的长期保存。

## 修改

- `community-mobile/app/lib/read_path.dart`
- `community-mobile/app/test/widget_test.dart`
- `community-mobile/WINDOWS_WORKLOG_L28.md`
- 根目录 `SESSION_LANES.md` 的 L28 行。

## 验收

项目根目录执行 `. .\enter-community-env.ps1`，使用项目 README 的 Flutter/Pub 镜像环境变量。

- `flutter test --concurrency=1`：**19 passed、1 skipped**；被跳过的联合用例由下面的脚本单独运行。引用回复组件测试验证用户正文、真实摘录、响应丢失后查询不重发、同一楼层第二次发表使用新的请求标识及待审反馈。
- `flutter analyze`：`No issues found!`。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，三端读取同一临时数据库的账号、102#3、Q-A 与 source-01；Q-A 仍为 `pending_verification`。该脚本没有通过 UI 实际发送本轮新回复，引用 UI 由组件测试覆盖。
- 在 `community-mobile/app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**，存在既有 Gradle/AGP 弃用提示。产物 `app/build/app/outputs/flutter-apk/app-debug.apk`，182,617,170 字节，SHA-256 `7F23EEB5A5FB22E2D4BBF8E05423E3196BAA332A38A6D3A073E3972ECEA18FB8`，指向模拟器 API `http://10.0.2.2:8000`。
- 本轮未在 Android AVD 或实体手机操作新回复编辑器；跨进程恢复、账号切换中的回复恢复尚未做专项实机验收。

## 同步

本轮两个源码/测试文件与本记录按 SHA-256 同步至独立 `community-local-baseline`，仅本地提交；根目录车道表不在快照中。具体提交号见 L28 车道。未更改锁文件、远端或服务器检出。
