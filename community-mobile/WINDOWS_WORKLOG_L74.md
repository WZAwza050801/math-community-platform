# L74 Flutter 讨论回复账号与服务隔离

日期：2026-11-27；Windows，Flutter 3.50.1、Dart 3.14.0、Node 22 和 Python 3.12，使用合成数据。没有修改线上服务或真实研究库。

## 修改

- `app/lib/read_path.dart`：在讨论页面的 Flutter 状态恢复数据中，按账号和服务地址隔离回复内容、引用、请求标识和待确认状态；服务变化时重新读取讨论。发起状态查询和提交时固定原请求信息，忽略旧账号、旧服务或已失效操作的迟到响应，不让旧操作解锁新的提交。
- 来源不明的旧版回复先保留，用户确认归属且当前没有回复草稿后才恢复；损坏的待恢复记录不会自动覆盖，提供经确认的清除入口。切换服务后同编号账号不会自动看到旧服务的草稿。
- `app/test/widget_test.dart`：覆盖跨服务同编号账号、切换和状态恢复后保留待确认标识、迟到失败并发、旧版确认及损坏记录。更新 `app/README.md`、`app/MAC_HANDOFF.md`。

## 验收

- 在隔离临时 L73 基线源码副本中，新增跨服务测试先失败：服务 B 中暴露了服务 A 的待确认回复；在本轮代码中通过。
- 根目录 `. .\enter-community-env.ps1` 后，在 `app` 执行 `flutter test --no-pub --concurrency=1`：**76 passed、2 skipped**。两个跳过项由联合脚本单独运行。随后仅扩充现有测试以加入 Flutter 状态恢复重启，定向运行该测试通过；应用源码未再变更。
- `flutter analyze --no-pub`：无问题。`node community-mobile\scripts\joint_acceptance.mjs`：两个 Flutter 联验分别通过，结果 `ok: true`，核对同一合成账号、讨论楼层、问题及来源。该联合测试不覆盖本轮页面切换并发，后者由组件测试覆盖。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 大小 226427347 字节，SHA-256 `25296A727391DC76F4DE6C415DEEC84B2D99F36B33BA50760739C15BDE003DC4`。该 APK 本轮未安装到模拟器或实体手机。

## 限制与交接

回复草稿由讨论路由的 Flutter 状态恢复管理，**不是跨路由持久化草稿**：正常返回并销毁讨论页后不保证保留。因此目前不能声称用户离开讨论页去“我的”换号后一定能恢复草稿；应进一步实现跨页面的安全存储并用真实导航流程验收。系统不提供恢复状态、强停、卸载、清除数据或换设备也可能丢失；本地状态未额外加密。账号注销后的回复草稿清理、Android 实体机、iOS、真实微信和正式身份仍需单独验收。

本轮文件需逐项同步至独立 `community-local-baseline` 并本地提交；原工程、独立快照与服务器检出不会自动同步，未推送或发布。原 8000 演示站和其他微信项目未重启或切换。
