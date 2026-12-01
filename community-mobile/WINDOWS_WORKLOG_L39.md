# L39 Flutter 举报跨会话恢复

日期：2026-11-26。Windows；Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、Android 35 AVD `app01-poc`。仅使用隔离合成账号及临时 SQLite。

## 实现

- 举报发送前将原规则、说明、主题及楼层和请求标识写入应用专用目录，按服务器地址、账号、主题、楼层计算文件名；不保存会话令牌。重新打开后先查询 L38 的本人举报回执，服务器未找到时才重发原内容和编号。成功后删除匹配的记录；本地读取或保存失败时阻止新举报发送，错误或损坏的记录不会被当成新请求。
- 发送和恢复期间过滤切换账号后的旧回执，并清空弹窗里的旧说明。设备本地文件包含未加密的举报说明；清除应用数据、卸载或换设备会失去恢复记录。写入被系统意外中断时记录可能损坏，此时页面安全地停止发送，但目前没有界面修复该记录。已知先前请求结果未知、恢复重试被永久拒绝时也没有用户主动放弃界面。
- `community-mobile/app/lib/report_store.dart`、`community_api.dart`、`read_path.dart`；`test/report_store_test.dart`、`widget_test.dart`、`live_api_test.dart`；`pubspec.yaml`、`pubspec.lock`、`README.md`、`MAC_HANDOFF.md`、本记录及根目录 L39 车道。新增 `path_provider 2.1.6` 与 `crypto 3.0.8` 及锁定的传递依赖；官方接口说明见 https://pub.dev/documentation/path_provider/latest/path_provider/getApplicationSupportDirectory.html 。

## 验收

- 根目录 `. .\enter-community-env.ps1` 并设置项目 README 中的 Flutter/Pub 镜像；App 执行 `flutter pub get --enforce-lockfile` 成功；`flutter analyze` 无问题；`flutter test --concurrency=1` **31 passed、1 skipped**（跳过项由联合脚本执行）。此后新增的损坏记录检查与已有文件存储检查单独执行 `flutter test test/report_store_test.dart` **2 passed**；扩展的实站账号隔离回执用例单独执行通过。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同一合成账号 `user-a`、讨论 `102#3`、问题 `Q-A` 和同一数据库；两端提交后 Q-A 仍为 `pending_verification`。该脚本验证跨端阅读和发表，不是三端举报 GUI 验收。
- `app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**，保留已有 Gradle/AGP 弃用提示及新依赖的 AndroidManifest 提示。APK 196,951,826 字节，SHA-256 `6B739AD196AAC8DF9E314C9039FA423C03F0ACF971382380856F318C72ABB3A0`，连接模拟器宿主机 `http://10.0.2.2:8000`。
- Android 35 AVD 安装 APK，用合成账号登录并打开 `102#3` 举报。填写合成说明后停掉专用测试网站，提交时确认应用私有目录出现待确认记录；强制停止 App，再启动同一个隔离数据库的网站并重新登录。原楼举报恢复相同说明且不可编辑；重试先查询回执再发送，服务器记录 GET、POST 各一次，显示受理，设备上的待确认文件随后消失。此模拟的是请求发出前网站不可达与应用进程强停，不是服务器已受理后丢失响应；后者由组件测试模拟。AVD 和专用服务均已停止，临时数据库保留以供排查。
- 实体 Android 与 iOS/Mac 未实测；微信 IDE 完整编译和真机未由本轮覆盖。

## 同步

上述代码、锁文件、测试与文档逐项同步到独立 `community-local-baseline` 并哈希核对，提交号见 L39 车道。根车道表不在该快照中。仅本机提交，未推送或修改服务器、正式研究库。
