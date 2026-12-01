# L153：Flutter 发表主题类型（2026-11-28）

## 修改

- `app/lib/read_path.dart` 的主题发表增加类型选择，写入账号及服务隔离的草稿与系统恢复状态；在提交或未找到待确认回执后的重试前核查 `/api/v1/capabilities`，带类型的提交和查询回执必须一致，否则保持待确认。旧服务、网络问题和换账号不应静默发送丢失类型的请求。
- `app/lib/account_draft_store.dart` 向后兼容原有五、六字段草稿，并接受七字段类型草稿；旧稿的类型不推断，`community_api.dart` 对未标注类型保持原请求体。未知类型可见为“类型未识别”，不会直接提交。
- `app/test/account_draft_navigation_test.dart` 覆盖重启恢复、同类型原意图重试、旧服务拒绝发送、回执缺失及原有旧草稿；`app/test/widget_test.dart` 调整因新增控件产生的滚动测试。`app/test/joint_acceptance_test.dart` 和 `scripts/joint_acceptance.mjs` 让 Flutter API 创建合成 `proof_attempt`，核对网站和小程序读取与重试一致。

## 验收

- Windows，根目录 `. .\enter-community-env.ps1`；Flutter 3.50.1 / Dart 3.14；`flutter --no-version-check test --no-pub --reporter expanded`：260 passed、2 项联合验收另跑；`flutter --no-version-check analyze --no-pub`：No issues found。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过、隔离合成数据库 `ok: true`，App 与小程序创建的类型均为 `proof_attempt` 并在另一客户端读取。此测试通过 API 创建，不等于实体设备上操作类型选择控件。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功。另存 `app/build/app/outputs/flutter-apk/app-demo-8999-l153-debug.apk`，SHA-256 `19B226C1972C07A1A278EAC4E092C08448A31F004F07786ED95DEDF58A38E025`；原 `app-debug.apk` 已恢复并核对。`10.0.2.2` 仅用于 Android 模拟器访问本机，不适用于实体手机。
- `adb devices -l` 未发现设备；本轮未操作 Android 模拟器或真机，也未在 Mac/iOS 构建。8999 网站仍为旧进程，不能保存类型；客户端会保留草稿并提示。网站 226 passed、小程序 368 passed/1 skipped 沿用 L151/L152；微信统计连接错误仍待核。

## 下一步与同步

- Flutter 专题列表、讨论和本人发表的类型显示仍待实现；需在支持类型的隔离服务上实际走查三端界面和设备。类型不代表问题已解决或自动编入档案。
- 原目录、本地 Git 快照和服务器检出不自动同步，本轮源码与记录需核对后同步本地快照；未推送或部署，快照号见根目录车道登记。
