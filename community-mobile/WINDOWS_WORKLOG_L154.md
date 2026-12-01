# L154：Flutter 阅读主题类型（2026-11-28）

## 修改

- `app/lib/read_path.dart` 统一显示普通讨论、证明尝试和新问题，旧主题缺失或 null 不推断，未知值显示“类型未识别”；专题置顶与普通列表、讨论详情和本人发表使用同一映射。
- `app/test/community_position_test.dart`、`discussion_likes_test.dart`、`account_draft_navigation_test.dart` 验证已知、未知、缺失类型，以及专题与讨论撤下后标签清除、待审主题仅本人查看。

## 测试和限制

- Windows，根目录 `. .\enter-community-env.ps1`；Flutter 3.50.1 / Dart 3.14；`flutter --no-version-check test --no-pub --reporter expanded`：262 passed、2 项联合验收另跑；`flutter --no-version-check analyze --no-pub`：No issues found。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过、隔离数据库 `ok: true`，微信和 Flutter API 创建的 `proof_attempt` 可由另一端读取；本轮类型显示由控件测试验证，未在设备上实际点击。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功；另存 `app/build/app/outputs/flutter-apk/app-demo-8999-l154-debug.apk`，SHA-256 `92F8ED87EF9861C86577B2F22C8E89B24EF096017729685790AF605ED206A63D`；原 `app-debug.apk` 已恢复。该地址只供 Android 模拟器访问本机。
- 本轮未操作 Android 模拟器、实体机或 iOS；网站 226 passed、小程序 368 passed/1 skipped 沿用 L151/L152。8999 旧网站进程尚需适时重启，微信统计请求连接关闭和类型页 GUI 待核。

## 下一步与同步

- 在支持类型的新本机服务上进行三端页面实际走查，分别核对旧服务、空类型、撤下、旧待确认稿和重复提交；真机、iOS、正式服务仍需对应条件。
- 原工程、本地 Git 快照和服务器检出互不自动同步。本轮文件核对后同步本地快照，不推送或部署；快照号见根目录车道登记。
