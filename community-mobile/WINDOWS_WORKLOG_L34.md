# L34 Flutter 本人数据与会话隔离

日期：2026-11-26。环境：Windows、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；测试使用合成账号和隔离服务。

## 修改

- 账号切换或退出时清除本人通知、风评、申诉输入、个人资料和本人发布列表；通知和风评请求的迟到响应按会话及请求次序过滤。
- 登录、退出、注销的异步回执只在发起它的会话仍有效且没有更新的账号操作时更新本地会话。界面忽略未成为当前会话的登录或退出/注销结果。
- 修改 `community-mobile/app/lib/community_api.dart`、`community-mobile/app/lib/read_path.dart`、`community-mobile/app/test/widget_test.dart`、本记录及根目录 `SESSION_LANES.md` 的 L34 行。

## 验收

- 根目录执行 `. .\enter-community-env.ps1`，在 `community-mobile/app` 执行 `flutter test --concurrency=1`：**24 passed、1 skipped**。跳过项为需独立共享服务的联合测试，L33 的联合脚本已单独运行通过。
- `flutter analyze`：`No issues found!`。新增受控异步测试覆盖登录、退出、注销回执迟到；通知和风评旧响应迟到；换号及退出时清除本人私有列表、申诉输入和资料。
- 按 App README 设置 Flutter/Pub 镜像，在 `app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**，有既有 Gradle/AGP 弃用提示。APK 182,620,685 字节，SHA-256 `8ACEB86FA7F4F500EE77B8DD096E3E9829D19620E3CDD97188BB2A70E84D4CA7`，API 地址为 `http://10.0.2.2:8000`。
- 本轮新版 APK 未在 AVD 或实体设备安装；原生换号、后台恢复和真实论坛身份仍待验。

## 同步

三项代码/测试文件和本记录逐项哈希核对后同步独立本地 Git 快照，提交号见根目录 L34 车道；未推送，未改锁文件或服务器检出。
