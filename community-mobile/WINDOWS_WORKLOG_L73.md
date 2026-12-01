# L73 Flutter 退出、换号与证明草稿恢复

日期：2026-11-27；Windows、Flutter 3.50.1、Node 22、Python 3.12/uv、Android API 35 AVD，使用隔离 SQLite 和合成账号。

## 修改

- `app/lib/read_path.dart`：证明和退回修订的内容、请求标识及待确认状态在主动退出或切换账号时进入 Flutter 状态恢复记录，按账号及服务地址隔离；重新登录原账号、原服务后恢复。跨服务切换清除旧账号的个人列表、资料和登录输入；旧请求不能覆盖或解锁新账号的提交。
- 旧版恢复数据若未记录服务来源，先保留为来源待确认状态，用户确认原账号和服务后才恢复；已有当前草稿时不覆盖。损坏的待恢复记录不自动覆盖，用户可确认清除。注销成功清理当前账号对应的活动草稿和同服务待恢复记录。
- `app/test/widget_test.dart`：覆盖退出、换号、Flutter 模拟状态恢复、来源不明确认、损坏数据、跨服务同编号账号、清除竞态及旧请求与新提交并发。更新 `app/README.md` 和 `app/MAC_HANDOFF.md`。

## 验收

- 根目录 `. .\enter-community-env.ps1` 后在 `app` 执行 `flutter test --no-pub --concurrency=1`：**72 passed、2 skipped**（联合用例单独运行）；`flutter analyze --no-pub`：无问题。新增退出/换号回归先在旧行为失败、修改后通过。
- Android API 35 AVD `app01-poc` 以只读、无窗口、不保存快照方式启动；中间测试构建指向独立站点 `10.0.2.2:8998`。实际填写合成证明、退出并重新登录，标题和正文均恢复；切换到另一合成账号时原稿不可见，切回原账号后恢复。模拟器和隔离站点已关闭，临时测试数据库已清理。此走查发生在最后增加服务对象切换时清理页面资料的保护之前；最终构建的该新增保护由组件测试验证，最终 APK 未再次在 AVD 安装。
- `node community-mobile/scripts/joint_acceptance.mjs`：两个 Flutter 联验单独通过，返回 `ok: true`；网站和小程序源码未改，其测试沿用 L71/L72。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；最终 `app/build/app/outputs/flutter-apk/app-debug.apk` 为 **226418629 字节**，SHA-256 `EC29B9186383E85F50B53DBE582910CE250894EABF737FDA45AA781AB6ED36D5`。

## 限制与交接

该机制使用 Flutter 状态恢复，不是持久草稿数据库；系统未提供恢复状态、普通关闭、强制停止、卸载、清除数据或更换设备时均不能保证草稿保留。恢复数据未额外加密。待确认的讨论回复仍使用原有独立恢复逻辑，其服务隔离和异常竞态应单独核对，不能由本轮证明/修订测试推断。实体 Android、iOS 和真实账号待验。原 8000 网站进程和其他微信工程未重启。

本轮相关源码、测试和文档需逐项同步到独立的 `community-local-baseline` 并本地提交；它与原工程及服务器检出不会自动同步，未推送或发布。
