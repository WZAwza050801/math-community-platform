# L91 Flutter 未提交举报草稿

日期：2026-11-27；Windows、Flutter 3.50.1 / Dart 3.14.0；合成账号、临时磁盘及隔离网站，未使用真实用户或服务器数据。

## 修改

- `app/lib/report_store.dart`：为未提交草稿提供独立命名空间和版本校验，按服务、账号、讨论及楼层隔离；注销清理排在已排队的写入之后，不清除其他账号或服务。与已有待确认举报分开存储，不保存令牌。
- `app/lib/read_path.dart`：编辑说明或原因时自动保存本机草稿，重开后恢复但不自动提交；提供确认清除。保存失败会提示并阻止静默关闭；会话失效时隐藏私人输入，若保存失败可在未登录状态复制未保存的说明。待确认举报优先恢复，提交前安全处理同一份草稿，服务拒绝时先恢复草稿再移除待确认记录。清除待确认记录后重新读取草稿版本，允许继续填写新内容。
- `app/test/report_draft_navigation_test.dart`、`report_unsent_store_test.dart`、`report_unsent_failure_test.dart`：覆盖恢复、账号/服务/楼层隔离、失效重登、保存失败、主动清除、并发版本、注销顺序和待确认去重；`widget_test.dart` 的内存存储补齐草稿模拟。`app/README.md` 和 `app/MAC_HANDOFF.md` 更新使用与交接。
- 修复前两个组件用例复现重开后草稿为空；新增清除待确认后再编辑用例先复现无法保存，再修复版本衔接。

## 验收

根目录 `. .\enter-community-env.ps1`：

- `community-mobile/app` 下 `flutter analyze --no-pub` 无问题；`flutter test --no-pub --concurrency=1 --reporter expanded`：155 passed、2 项联合验收 skipped。真实临时磁盘组件测试与模拟响应分别覆盖草稿和回执丢失；保存失败、拒绝后恢复失败、并发保存和注销清理也有专项。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验分别通过；该脚本不直接验证本次举报草稿，相关行为由专项和下述模拟器走查验证。
- Android 35 AVD `app01-poc` 以只读、无窗口、不保存快照方式运行，使用独立合成网站与指向 `10.0.2.2:8998` 的临时包：登录合成账号，在讨论 102 第 1 楼选择“垃圾信息”并填写 `L91-synthetic-note`，关闭举报窗口重开后原因及说明恢复；强制停止 App、重新打开并登录同一账号后再次恢复。隔离数据库中该说明的举报记录数为 0。临时站点、模拟器和隔离数据库已停止或清理；这不是实体机验收。
- 最终包 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 为 226,502,224 字节，SHA-256 `38ADA4367B09ABADCA757240B8F9BA83195C73B7F01F05D93E5470B6B95B29E4`。最终包未安装实体机；其地址用于模拟器访问宿主机。

## 限制与交接

本机举报草稿未额外加密、不跨设备同步；卸载或清除应用数据会丢失。若磁盘保存失败，关闭前需复制或明确放弃未保存内容。真实论坛与身份、微信 IDE、Android 实体机、Mac/iOS 和实际弱网设备仍待验；模拟器中未提交真实举报。

本车道源码、测试、README、Mac 交接和本日志须逐项同步至独立本地 Git 快照；提交号见根目录 `SESSION_LANES.md`。原目录、快照及服务器检出不会自动同步，未推送或发布。
