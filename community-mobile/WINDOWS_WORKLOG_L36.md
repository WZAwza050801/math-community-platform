# L36 Flutter 通知打开楼层

日期：2026-11-26。环境：Windows、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；使用合成账号和隔离服务。

## 实现

- 点击本人通知先标记已读、刷新通知列表，再按通知中的 `topicId` 和 `postNumber` 打开讨论；讨论页重新读取服务器的公开内容和当前楼层状态。没有有效目标的通知只显示已读。
- 通知操作进行中禁用重复点击，若会话或账号在异步操作期间变化则不执行旧跳转。
- 修改 `community-mobile/app/lib/read_path.dart`、`community-mobile/app/test/widget_test.dart`、本记录及根目录 `SESSION_LANES.md` 的 L36 行。

## 验收

- 项目根目录加载 `. .\enter-community-env.ps1`，在 `community-mobile/app` 执行 `flutter test --concurrency=1`：**27 passed、1 skipped**。跳过项由联合脚本独立运行；最近的联合脚本结果见 L33。
- `flutter analyze`：`No issues found!`。新增组件测试验证已读、访问 `102?postNumber=3`、返回后保持已读、楼层撤下后重开不出现旧内容和操作，以及异步标记期间切换账号不跳转。
- 按 README 设置 Flutter/Pub 镜像，在 `app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**，保留既有 Gradle/AGP 弃用提示。APK 182,626,673 字节，SHA-256 `7DA229594E8EAD14F9AC30E95BCA952659E8CE3164C1D7ACA6A66FFAB02E64AF`，API 地址为模拟器 `http://10.0.2.2:8000`。
- 本轮没有在 AVD 或实体设备操作通知。讨论页使用目标楼层编号读取，但本项没有证明长讨论在所有屏幕尺寸下能自动滚动到目标；真实通知/设备体验仍待验。

## 同步

两项代码/测试文件与本记录逐项哈希核对后同步至独立本地 Git 快照，提交号见 L36 车道。仅本地提交；未改锁文件、服务器检出或正式研究库。
