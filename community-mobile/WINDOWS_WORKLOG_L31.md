# L31 Flutter 投稿与本人列表换号隔离

日期：2026-11-26。环境：Windows、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；合成账号和隔离服务。

## 实现与文件

- 修复证明和退回修订在查询待确认提交结果期间换号，可能以新会话继续重发旧账号草稿的问题。开始操作时记录账号与令牌，异步结果返回时重新核验；变更后停止后续写入及旧结果更新。
- 本人主题/回复列表为请求记录会话与序号，忽略换号后迟到的旧响应，也避免旧响应覆盖较新的列表。
- 修改 `community-mobile/app/lib/read_path.dart`、`community-mobile/app/test/widget_test.dart`、本工作记录和根目录车道表 L31 行。

## 验收

- 根目录 `. .\enter-community-env.ps1`，在 `community-mobile/app` 执行 `flutter test --concurrency=1`：**21 passed、1 skipped**；跳过项为联合脚本独立运行的用例。新增受控异步测试覆盖两个投稿查询遇换号时不重发，以及 B 的列表先返回后 A 的迟到响应不覆盖 B。
- `flutter analyze`：`No issues found!`。
- 按 App README 设置 Flutter/Pub 镜像，在 `app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**；APK 182,618,727 字节，SHA-256 `7CD40A518FBB321448B14D76DA4471076252EB4E54EC7614891FB373C47BE0F7`，地址为模拟器 `http://10.0.2.2:8000`。有既有 Gradle/AGP 弃用提示。
- 本轮新版 APK 未在 AVD 或实体机安装；回复入口的上一版 AVD 结果见 L29。本次未修改小程序，小程序同类异步换号路径需另行处理。

## 同步

两项代码/测试文件和本记录逐项哈希核对后同步到独立本地 Git 快照，提交号见 L31 车道；未推送。未改锁文件或服务器检出。
