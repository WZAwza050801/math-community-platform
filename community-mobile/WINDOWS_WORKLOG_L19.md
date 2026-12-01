# L19 Windows 工作记录：Android D07 进程恢复

日期：2026-11-26。车道：L19。环境：Windows 11、Flutter 3.50.1 / Dart 3.14.0、Android 35 AVD `app01-poc`。本项使用本机合成网站和合成账号，不访问服务器正式检出或研究库。

## 本轮实现

- 在 `CommunityApp` 启用 Flutter restoration scope；首页导航选中项可恢复。
- 搜索、新闻、讨论、问题、来源和专题页改为带可序列化实体参数的 restorable route；页面列表与搜索输入保留恢复标识。搜索恢复后重新读取结果。
- 「我的」页的证明标题、正文、`intentId`、提交状态和所属 `forumUserId` 使用 Flutter restoration properties 保存。进程恢复后不恢复登录令牌；用户先重新登录，只有原账号可继续使用草稿。换账号时清空草稿；退出或注销也清空。请求结果未知时保留原 `intentId`，编辑内容后才生成新标识。
- 该实现覆盖 Android 系统保存并恢复 Activity 状态的进程回收场景；它不是长期草稿数据库，不保证强停、卸载、清除应用数据或系统不提供恢复状态时仍保留。状态由平台恢复机制管理，未做本地加密持久化。证明草稿含研究文本，后续如需长期离线保存，应另作安全存储决策。

## 修改文件

- `community-mobile/app/lib/read_path.dart`
- `community-mobile/app/test/widget_test.dart`
- `community-mobile/WINDOWS_WORKLOG_L19.md`
- 根目录 `SESSION_LANES.md` 的 L19 行更新为本轮结果；该文件不属于 `community-local-baseline` 快照。

## 验收命令与结果

在项目根目录加载共享工具链：

```powershell
. .\enter-community-env.ps1
Set-Location .\community-mobile\app
dart format lib\read_path.dart test\widget_test.dart
flutter test --concurrency=1
flutter analyze
```

- `flutter test --concurrency=1`：15 passed；1 个联合服务用例按设计跳过，由 `scripts/joint_acceptance.mjs` 单独执行。
- `flutter analyze`：`No issues found!`。
- 新增回归覆盖新闻 → 讨论 102#3 → Q-A → source-01 的栈恢复、搜索词恢复并重取结果，以及待提交证明在重新登录后按账号恢复。证明用例模拟“服务端已创建主题但客户端响应丢失”；同账号重试复用原 `intentId`，服务端只计一次创建；B 账号登录后不能读取 A 的草稿。另有已有用例覆盖编辑后改用新标识。
- 项目站点的幂等实现按账号、动作和 `intentId` 查已保存响应；同一标识正文相同会回放原响应，正文不同返回 409。此客户端以相同标识安全重试，未增加单独的提交状态查询 API；这与 D07 文案中的“重发前先读取权威状态”不同，完整平台化方案仍可评估。

Android debug 构建（在项目根目录加载环境后执行）：

```powershell
. .\enter-community-env.ps1
Set-Location .\community-mobile\app\android
.\gradlew.bat assembleDebug --init-script .\gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="
```

- 结果：`BUILD SUCCESSFUL`。输出有当前 Gradle / Android Gradle Plugin 弃用提示。
- APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`
- 大小：182,597,791 字节；SHA-256：`8052668F59EAB3185810BEA7B5C0CC4F8BB4CFFEC1A3B06D098C2E0023B136FD`
- 构建 API 地址为 Android 模拟器可访问的 `http://10.0.2.2:8000`；宿主合成网站 `/health/live` 返回 `{"status":"live"}`。

Android 35 AVD `app01-poc` 运行验收：

- 安装该 APK 并读取合成首页；走新闻 → 讨论 102#3 → Q-A → source-01。
- 按 Home 将应用置于后台，`adb shell am kill edu.example.mathcommunity.community_app` 后 `pidof` 为空；打开最近任务并点击原任务卡片，恢复到 source-01。
- 系统返回回到 Q-A；应用内「返回讨论 102 第 3 楼」回到原讨论楼。恢复后的问题仍显示“当前状态待核验”。
- 该项实测的是 AVD 的后台进程回收和最近任务恢复，不等同实体手机、低内存厂商策略或 TalkBack 验收；没有使用 `force-stop`，也未测真实 OAuth 账号。

## 快照同步与下一步

- `community-local-baseline` 是独立 Git 快照。本轮审查后将上述三个 L19 文件复制到快照并本地提交；不推送。根目录车道表不在该快照内，仍由原工作区维护。
- Android 真机、iOS/Mac、长期加密草稿、真实账号登录和微信开发者工具 GUI 编译仍分别需要实体设备、Mac/产品安全决策或用户在工具中确认“信任并运行”。
- L13 车道仍负责 `community-mobile/ACCEPTANCE.md`、README 和微信 GUI 验收；本轮不改这些文件。
