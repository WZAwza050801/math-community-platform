# L89 失效后的待确认回复

日期：2026-11-27；Windows、Flutter 3.50.1 / Dart 3.14.0；使用合成账号、临时磁盘和隔离网站，不修改服务器或真实数据。

## 问题与修改

- 复现：回复草稿读取尚未完成时会话失效，原账号重登后页面可能一直停在读取中。`app/test/session_disk_expiry_test.dart` 的首个专项在修复前失败：预期重新读取两次，实际只有一次。
- `app/lib/read_path.dart`：失效时使进行中的旧草稿读取失效，清除其加载标记；原账号重新登录后重新读取。已完成加载或正在保存的草稿状态不在此处重置。测试同时确认迟到的旧读取不会覆盖新读取结果。
- `app/test/reply_navigation_test.dart`：使用临时磁盘和模拟接口，覆盖回复响应丢失、查询时会话失效、其他账号不可见、页面重建、原账号登录后查到原回复；检查只发送一次且查询使用相同标识。
- `app/test/live_api_test.dart`：隔离网站实际创建回复、撤销会话、重新登录并查询，再以相同标识重试，确认仍是原楼层；响应丢失由测试情景模拟，并非实际网络故障注入。`app/README.md`、`app/MAC_HANDOFF.md` 记录恢复行为与 iOS 待验。

## 验收

根目录 `. .\enter-community-env.ps1`：

- `community-mobile/app` 下 `flutter analyze --no-pub` 无问题；`flutter test --no-pub --concurrency=1 --reporter expanded`：136 passed、2 项联合验收 skipped。单独运行草稿中断专项：2 passed；临时磁盘回复专项：6 passed；隔离站 `live_api_test.dart`：3 passed。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验分别通过；此脚本不覆盖本车道的失效草稿场景。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 226,490,538 字节，SHA-256 `385D423178AAE5CB934E64355342E3AAC08D9B6CAE718963E0AF3C8D9BF9C729`。`adb devices` 未列出设备；该包使用模拟器访问宿主机的地址，未安装或真机验收。

## 限制与交接

实际微信模拟器、Android 实体机、Mac/iOS、真实身份和真实论坛仍待验收；当前站点没有自动续期。临时磁盘自动化与服务端隔离测试分别验证，不能视作真实网络故障下的完整设备实测。

本车道源码、测试、README、Mac 交接与本日志须逐项同步到独立本地 Git 快照，最终提交号见根目录 `SESSION_LANES.md`。原目录、快照及服务器检出不自动同步；未推送或发布。
