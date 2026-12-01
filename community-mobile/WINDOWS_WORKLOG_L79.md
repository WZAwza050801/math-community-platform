# L79 Flutter 账号私有操作及换号竞态

日期：2026-11-27。Windows；项目环境脚本 `. .\enter-community-env.ps1`；Flutter 3.50.1、Dart 3.14.0；使用合成账号、隔离网站和临时数据库。

## 修改

- `app/lib/read_path.dart`：登录、资料保存、屏蔽与解除屏蔽、申诉、通知及讨论楼层的屏蔽作者操作校验原账号和原服务。切换服务、换号、注销或离页后，忽略不再属于当前页面的迟到结果；旧通知不会进入新服务或解除新请求的进行中状态。资料、屏蔽、申诉进行中禁用重复操作。
- 在初始草稿归属尚未建立时登录另一账号，也清除上一账号的私人列表和申诉、屏蔽输入；同一账号重新登录保留未提交的申诉文字。旧版分别复现 A 的资料响应覆盖 B 的提示，以及 B 登录等待加载期间 A 的申诉内容仍在页面上。
- `app/test/private_operation_race_test.dart`：新增 10 项隔离测试，覆盖上述场景、离页后请求失败、同账号同令牌切换服务、旧通知及重复申诉。
- `app/README.md`、`app/MAC_HANDOFF.md`：更新运行行为和 Mac/iOS 交接。

## 实际验收

- `flutter test --no-pub test/private_operation_race_test.dart`：10 项通过；修复前跨账号资料覆盖、换号残留和跨服务登录错误均有失败复现。
- `flutter test --no-pub --concurrency=1 --reporter expanded`：118 项通过，2 项联验测试在普通全量运行中按设计跳过，已由下述联合验收分别运行通过。
- `flutter analyze --no-pub`：无问题。
- 根目录执行 `node community-mobile/scripts/joint_acceptance.mjs`：两个 Flutter 联验用例通过，合成数据库结果 `ok: true`；网站、小程序、App 验证同一账号、102#3 楼、Q-A 与 source-01，相互读取发表内容；总体证据撤回后状态恢复为待核验。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功，`app/build/app/outputs/flutter-apk/app-debug.apk` 大小 226479464 字节，SHA-256 `DB125996F3D9D0DB43B77B9E2423061E4E4B82BBF557F368573A93D5F3AA9C76`。该地址只适用于 Android 模拟器访问本机服务。
- `adb devices -l`：未检测到连接的 Android 设备，未做本轮设备验收。

## 限制与交接

自动化使用合成数据，不能替代 Android、iOS 或微信真机、真实身份及弱网验收。微信开发者工具当前窗口仍是其他项目，本轮未切换其项目、上传或发布；数学社区完整 IDE 编译与模拟器走查仍待完成。数学总体证据冲突时的产品展示及裁决尚待负责人决定。本机快照和服务器均为独立目录，不自动同步；本车道文件按登记逐项同步本地 Git 快照并核验，提交记录见根目录 `SESSION_LANES.md`，不推送、不部署。
