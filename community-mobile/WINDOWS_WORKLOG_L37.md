# L37 Flutter 讨论目标楼层定位

日期：2026-11-26。环境：Windows、Flutter 3.50.1 / Dart 3.14.0、Android API 35 AVD；使用合成数据及隔离 SQLite。

## 实现

- 指定第 2 楼及之后的楼层时，在讨论顶部显示标明编号的目标楼层，并提供独立的可滚动正文区域。正文和公式仍使用同一渲染组件；下方保留按楼层编号排列的完整讨论，因此目标楼层在定位区与完整列表中各出现一次。
- 目标不存在或已撤下时不显示旧正文；仍使用服务器返回的状态。没有通过长列表自动滚动定位，改为直接展示目标副本，避免等待大量楼层布局。
- 修改 `community-mobile/app/lib/read_path.dart`、`community-mobile/app/test/widget_test.dart`、本记录及根目录 `SESSION_LANES.md` 的 L37 行。

## 验收

- 项目根目录加载 `. .\enter-community-env.ps1`，在 `community-mobile/app` 执行 `flutter test --concurrency=1`：**28 passed、1 skipped**；跳过项由联合脚本独立执行。新增测试使用 100 楼讨论，在 360、768、1440 逻辑像素宽度进入第 78 楼，目标区域出现在视口并含目标正文。
- `flutter analyze`：`No issues found!`。既有测试继续覆盖引用、举报、返回、长公式和撤下内容。
- 设置 README 所列 Flutter/Pub 镜像，在 `app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**，有既有 Gradle/AGP 弃用提示。APK 182,627,394 字节，SHA-256 `5D0FF267A43098DF275601A21A63985A44862D4D226BD183F1D34717A51FFBFB`，API 地址 `http://10.0.2.2:8000`。
- Android 35 AVD `app01-poc` 安装该 APK；独立合成网站由 `uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 8000` 启动。实际从新闻进入 102#3，UI 显示目标正文、长公式及引用/举报入口；在定位区域内滑动后正文随之滚动。公式局部视口宽 975 / 屏幕 1080 像素，页面未出现整页横滚。网站对应请求 HTTP 200。AVD 与专用网站进程验后关闭。
- 实体 Android、屏幕阅读器与 iOS 未验；100 楼场景的三种尺寸是 Flutter 组件测试，并非实体设备实测。

## 同步

两项代码/测试文件与本记录逐项 SHA-256 核对后同步至独立本地快照，提交号见根目录 L37 车道；仅本地提交，未推送。未改锁文件、服务器检出或正式研究库。
