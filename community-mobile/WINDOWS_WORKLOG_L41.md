# L41 Flutter 网络错误与问题列表

日期：2026-11-26。环境：Windows，Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、Android 35 AVD `app01-poc`。使用独立测试网站与合成 SQLite。

## 发现与修改

- Flutter 的连接建立原有限时，但服务器连上后若响应或响应体卡住没有总时限；部分页面只捕获 API 错误，断网异常可能导致加载状态无法结束。现为完整 HTTP 请求设 12 秒上限，连接失败、超时、中断、TLS 与不可识别响应转成用户可见的 API 错误。未知的写入结果使用状态 0，不将超时误当成确定未写入；超时不保证服务器没有处理请求，具体写入仍需各自的幂等恢复机制。
- 首页在连接网站时不再预填演示新闻或热帖；刷新期间清空旧结果，断网展示错误，较早的异步响应不能覆盖较新结果。纯离线夹具模式仍可用于测试。
- 开放问题入口原先始终使用固定的 `Q-A` 演示条目。连接网站时现在读取 `/api/v1/problems`，支持刷新、空与错误状态、服务器游标加载后续页、去重及忽略过期请求；点击使用真实问题编号打开详情，不从特例推导原题已解决。
- 修改 `community-mobile/app/lib/community_api.dart`、`read_path.dart`、`app/test/api_transport_test.dart`、`widget_test.dart`、`live_api_test.dart`、本记录和根目录 L41 车道。

## 验收

- 根目录 `. .\enter-community-env.ps1` 并设置 README 所列 Flutter/Pub 镜像，在 App 执行 `flutter analyze`：无问题；`flutter test --concurrency=1`：**41 passed、1 skipped**。跳过项通过根目录 `node community-mobile/scripts/joint_acceptance.mjs` 单独执行，结果 `ok: true`、同一合成账号及数据库，Q-A 仍 `pending_verification`。
- 新增真实本机 HTTP 测试覆盖响应体持续不结束、连接失败和无效 JSON；组件测试覆盖首页断网无夹具、旧响应迟到、问题列表分页、错误和刷新竞争；隔离网站实测问题列表 `limit=1` 两页的编号不同。
- `app/android` 运行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**；APK 196,951,826 字节，SHA-256 `2B211852C054D9CD809CA37A227D4EBF38F9755FF5D55BA6C0FF555E6501C415`，目标 `http://10.0.2.2:8000`。Gradle 仍有既有弃用提示。
- Android 35 AVD 安装新 APK，隔离网站在线时问题列表显示 Q-A 与 Q-B；点开 Q-A 显示总体待核验、已接受的特例单列。停掉专用网站后刷新问题列表及切回首页，均出现连接错误且不显示旧演示条目。AVD 与专用网站已关闭。
- 小程序问题列表目前只取接口第一页；微信 IDE 当前活动窗口是另一项目 `pz-wx-catalog-de43`，未切换或操作，数学社区 GUI 编译/真机仍待可用窗口验收。Android 实体设备和 iOS 待验。

## 同步

上述代码、测试与记录逐项哈希核对后同步至独立 `community-local-baseline`；提交号见根目录 L41。仅本机提交，不推送，不改变服务器检出或正式研究库。
