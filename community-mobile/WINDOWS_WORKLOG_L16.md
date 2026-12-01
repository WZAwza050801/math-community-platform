# L16 Flutter 新证明提交与重复操作验收

日期：2026-11-26。环境：Windows PowerShell、Flutter 3.50.1 / Dart 3.14.0、Android SDK 36、API 35 AVD `app01-poc`。接口数据仅为本机合成演示数据；未访问正式库或服务器检出。

## 修复内容

- `app/lib/read_path.dart` 的 Flutter「我的」页原先将每一次证明发表都固定为 `app-proof-01`，独立新稿会和先前请求共用幂等键。
- 每个编辑会话现在生成新的请求标识；提交期间锁定证明输入和按钮，避免请求中的载荷与屏幕内容分离。遇到 API 或网络错误时保留当前标识，原内容可安全重试。
- 服务端确认提交后禁用重复提交。用户编辑标题或正文后，恢复提交并生成新的请求标识。
- 新增 widget 回归覆盖延迟失败、同稿重试标识不变、提交中输入锁定、成功后重复点击不发请求，以及编辑新稿后使用不同标识。

## 验证

从工作区根目录执行 `. .\enter-community-env.ps1`，在 `community-mobile\app` 执行：

```powershell
dart format lib/read_path.dart test/widget_test.dart
flutter test --concurrency=1
flutter analyze
```

- 回归用例按 TDD 先在旧行为上失败：成功后仍允许重复调用；修复后专用用例通过。
- Flutter 全量测试：12 passed、1 skipped。唯一跳过项是由 L15 联验脚本提供共享 API 的专用用例；既有联验脚本仍是该用例的运行入口。
- `flutter analyze`：`No issues found!`。
- 在 `community-mobile\app\android` 执行项目 Gradle 镜像构建：`gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`，`BUILD SUCCESSFUL`。构建有既有 AGP/Gradle 弃用警告。
- API 35 AVD 已安装并启动最新 debug APK。UIAutomator 观察到 Flutter 首页、合成网站新闻标题、十大热帖和四个导航入口；运行后关闭 AVD。没有实体 Android 手机连接。
- APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，182,582,994 字节，SHA-256 `9DCB2227076B938BFE2525E18E3F57DF732A27FA898E3018B4A2FF30DED401AD`；origin 为 `http://10.0.2.2:8000`。

## 文件与限制

- 修改：`app/lib/read_path.dart`、`app/test/widget_test.dart`；本回执及 `ACCEPTANCE.md` 记录验收结果。
- 这证明 Flutter 首版演示发表表单中的幂等与重复点击规则，不等于完整编辑器、草稿跨进程恢复、正式认证、实体 Android 或微信真机验收。
- 四个本地变更文件同步到独立 `community-local-baseline` 后记录提交；不推送 GitHub、不修改服务器检出。详见根目录 `SESSION_LANES.md` 的 L16 行。
