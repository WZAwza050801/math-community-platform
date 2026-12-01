# L83 Flutter 公开个人页

日期：2026-11-27；Windows；Flutter 3.50.1、Dart 3.14.0，合成数据和隔离 SQLite。

## 修改

- `app/lib/read_path.dart`：新增支持路由恢复的公开个人页；讨论楼层“查看作者资料”及“我的”入口可打开公开昵称、简介、研究方向、公开信任等级和公开主题；主题进入首楼，返回时重查。只保存公开字段，过滤无效和明确标记为非公开的主题；切换服务、离开页面后忽略过期响应，错误状态支持重试。
- `app/test/public_profile_test.dart`：4 项组件测试覆盖作者入口、公开主题返回后状态重查、本人入口、失败重试、切换服务后的迟到响应及进程恢复重读；`app/README.md` 与 `app/MAC_HANDOFF.md` 更新操作和 iOS 交接。

## 实际验收

根目录 `. .\enter-community-env.ps1`：

- `app` 目录 `flutter test --no-pub --concurrency=1 --reporter expanded`：122 passed、2 联验用例跳过；两个跳过项由联合脚本分别运行通过。`flutter analyze --no-pub`：无问题。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，合成账号、讨论 102#3、Q-A 与来源一致。公开个人页的撤下重查由模拟响应组件测试覆盖，非此联合脚本的断言。
- Android 35 AVD `app01-poc` 以只读、无窗口、不保存快照方式启动，使用临时测试包 `COMMUNITY_ORIGIN=http://10.0.2.2:8998` 和独立合成网站。实测新闻 → 讨论 102 第 3 楼 → 林安公开资料 → 公开主题首楼 → 返回资料 → 返回原第 3 楼；公开资料显示合成简介与公开等级。临时站点和模拟器已停止，临时测试数据库已清理。这不是实体机或 iOS 验收。
- 最终 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 为 226488188 字节，SHA-256 `41C065A654FB9881D46A24EEF168BC9AC5963EC969C64EBD432D65B93EF4AA2A`。最终包使用模拟器地址，未另行安装到实体手机。

## 限制与交接

离线夹具未提供公开个人资料，页面会提示连接网站。真实论坛的公开权限、真实身份、Android 实体手机以及 Mac/iOS 需分别验收；本轮没有推送、发布或修改服务器。独立 `community-local-baseline` 按车道逐项同步核验，提交记录见根目录 `SESSION_LANES.md`，原目录与服务器检出不自动同步。
