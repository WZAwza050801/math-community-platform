# L77 注销后的待确认举报清理

日期：2026-11-27；Windows、Node 22、Python 3.12/uv、Flutter 3.50.1、Dart 3.14.0。仅使用合成账号和隔离数据库，未发布或修改正式研究库。

## 修改

- 小程序 `pages/me/index.js`、`pages/report/index.js`、`utils/client.js`：只有收到有效注销回执才尝试清除原服务、原账号的本机待确认举报；逐项比较注销前快照，发生变化的记录保留并提示，读取或删除单项失败不阻止处理其他项。账号注销进行中及本进程确认注销后阻止其新举报；退出、普通失效会话或结果不明不当作注销清理。迟到回执只处理原账号和服务，不退出新账号；相应清理原账号待恢复草稿，保留当前新会话的数据。
- Flutter `app/lib/report_store.dart`：举报存储按服务和账号排队；注销时从旧版扁平文件读取楼层并校验文件名归属，只删除可确认属于该账号的记录。损坏且无法判断归属的旧文件保留并报告，文件系统异常向上反馈；其他账号和服务不受影响。
- Flutter `app/lib/community_api.dart`、`read_path.dart`：校验注销回执；无效回执、网络错误和服务器异常提示结果未确认并保留记录。确认成功后分别尝试清理草稿和举报，本机失败或旧记录无法归属时提示；旧账号回执迟到不能退出新账号，同一 API 实例中确认已注销账号不能再新建本机草稿/举报，迟到的旧登录响应不能解除该保护。
- 新增 `miniprogram/test/report_closure_cleanup.test.js` 和 Flutter `app/test/report_cleanup_test.dart`；更新小程序 `participate.test.js`、Flutter `report_store_test.dart` 与 `widget_test.dart`、`contracts/README.md`、`app/README.md`、`app/MAC_HANDOFF.md`。

## 验收

- 根目录 `. .\enter-community-env.ps1` 后，在 `miniprogram` 运行 `node --test --test-reporter=spec`：**162 passed、1 skipped**；`community-mobile\scripts\wechat-local-check.ps1`：16 个 WXML、26 个 JavaScript，错误 0。空白注销回执在修复前复现为误注销，本机会话读取失败曾导致未处理异常，两项修复后均保留举报记录并提示。
- `test/participate.test.js` 用自己的临时端口和 SQLite：合成新账号提交举报，模拟服务器已受理但响应丢失，再通过小程序“我的”页面实际请求注销；原账号本机举报清除、另一账号本机举报保留，原会话返回 401、另一账号仍返回 200。
- 在 `app` 执行 `flutter test --no-pub --concurrency=1`：**108 passed、2 skipped**；一种独立草稿存储清理失败曾阻止另一存储清理，回归先失败、修复后通过并重跑全套。`flutter analyze --no-pub` 无问题；两个跨端跳过项通过 `node community-mobile\scripts\joint_acceptance.mjs` 单独运行，结果 `ok: true`。联合脚本验证账号、讨论、问题和来源，不等同于注销真机验证。
- Android `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 大小 226476699 字节，SHA-256 `77BC8192EE5A3C6DEDB95D42335B9C7C5CA948FFFECA464DAD25FD055E9821F3`。本轮未安装最终 APK 或操作实体手机。

## 限制与交接

本机举报记录未额外加密。Flutter 旧版损坏文件如果无法判断归属会保留；清理异常可能只完成部分记录。注销回执丢失时不能判断服务器是否已完成注销，因此不自动删除本机记录；需要检查账号状态。已确认注销的并发防护只在当前进程及当前客户端实例有效，且一台设备不会自动删除其他设备的本地数据；小程序若注销成功但会话写入失败后重启，仍需服务器拒绝已失效会话。Android 实体机、iOS、微信 IDE 完整编译及微信真机仍待验。

本轮未重启原 8000 演示站，也未切换其他微信工程。相关文件须同步独立 `community-local-baseline` 并本地提交；原工程、独立快照与服务器检出不会自动同步，未推送或发布。
