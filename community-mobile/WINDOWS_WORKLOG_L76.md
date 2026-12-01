# L76 Flutter 证明与修订跨页面恢复

日期：2026-11-27；Windows、Flutter 3.50.1、Dart 3.14.0、Node 22、Python 3.12；仅使用合成账号与隔离 SQLite。

## 修改

- `app/lib/account_draft_store.dart`：复用 L75 本机版本存储，在同一账号目录中使用保留槽分别存证明和修订；严格验证标题、正文、原稿版本、请求标识与待确认状态，不存令牌。按服务和账号隔离，同一 Dart isolate 内按账号排队，指纹比较防止旧页面覆盖；损坏记录不能自动覆盖，需确认清除。
- `app/lib/{main,community_api,read_path}.dart`：正式 App 启用存储，证明和修订切换栏目、退出重登及重启后可恢复。提交前必须先保存待确认请求标识，结果不明时先查状态。读取或保存失败时阻止提交；保存尚未完成时阻止栏目切换，失败且有未保存内容时提示用户处理。选择另一退回稿前须先提交或确认放弃当前修订，待确认修订不能放弃。注销后尝试清理当前服务和账号的证明、修订及回复记录，失败提示。
- `app/test/account_draft_store_test.dart`、`app/test/account_draft_navigation_test.dart`：覆盖真实底栏导航、重启换号、待确认恢复与不重复提交、写入失败、返回保护、修订覆盖保护、账号定向清理和存储冲突。更新 `app/README.md`、`app/MAC_HANDOFF.md`。

## 验收

- 真实底栏导航测试先在 L75 实现中复现：填写证明后切到新闻再返回，标题丢失。本轮实现后通过。
- 根目录 `. .\enter-community-env.ps1` 后，在 `app` 执行 `flutter test --no-pub --concurrency=1`：**96 passed、2 skipped**；两个跨端用例由联合脚本单独运行。`flutter analyze --no-pub`：无问题。
- `node community-mobile\scripts\joint_acceptance.mjs`：两个 Flutter 联验通过，输出 `ok: true`；核对隔离数据中的账号、讨论楼层、问题和来源。证明与修订草稿失败、注销及重试由本轮组件和存储测试覆盖。
- Android API 35 AVD `app01-poc` 以只读、无窗口、不保存快照方式启动；中间 APK 指向隔离合成站点 `10.0.2.2:8998`。实际登录合成账号，填写 `L76-Title` 与 `L76-Body`，切到新闻再回“我的”，两项保留；强制停止 App 后重新启动、登录原账号，两项仍保留。本次没有发表证明；修订结果不明、重投和不同账号由自动化测试验证，未在本次 AVD 中逐项操作。隔离站点、模拟器与临时数据库已关闭或清理。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 大小 226472582 字节，SHA-256 `D350A54353000C3979D97A5848C79262BDB3A7B89DADD2F674E0CABCD713CB5F`。最终包与 AVD 中间包源码相同、接口地址不同；最终包未再安装。

## 限制与交接

本机数据未额外加密，卸载、清除数据、换设备和设备损坏可能丢失；写入仅保证同一 Dart isolate 的排队与冲突检测，不保证跨进程、目录 fsync 或断电原子性。账号清理若发生文件系统异常可能部分完成并会提示。Android 实体机、Mac/iOS、真实平台账号与微信开发者工具仍须另行验收；两次模拟器强停演练不能证明所有系统杀进程时机均可恢复。

原 8000 演示站和其他微信工程未重启或切换。本轮文件须同步至独立 `community-local-baseline` 并本地提交；其与原工程及服务器检出不自动同步，未推送或发布。
