# L44 三端数学证据展示

日期：2026-11-26。环境：Windows、Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Android 35 AVD。仅使用可分发的合成夹具和隔离 SQLite。

## 修改

- 问题事件的 API 保留原有范围、类型、核验状态、日期精度、原始来源和更正字段，补充相应展示标签、经过安全检查的来源链接和公开时间线里的后续更正事件编号。`accepted` 显示为“已接纳”，仅描述事件记录状态；原题总体状态仍由服务端单独计算。未识别状态保留为未识别，不猜测已核验。
- 网站、小程序和 Flutter 的时间线展示事件编号、类型、适用范围与陈述、核验状态、来源及更正/撤回关系；对于特例明确提示其不自动改变原题状态。网站只把安全地址作为链接；移动端只把支持的站内来源或楼层映射为本地页面，其他原始地址以可复制文本保留。Flutter 将证据内容加入无障碍语义，并提供来源地址复制按钮。
- 修复离线夹具缺失 `source-02`：导出器提取问题及事件引用的站内来源，写入 `sourceDetails`；同步共用、小程序和 Flutter 三份夹具，并修正导出器旧的小程序讨论路径。小程序与 App 离线演示也能打开特例对应来源，不错指原题来源。
- 修改 `community-web/site_app/read_api.py`、`export_contract.py`、`templates/problem.html`、`tests/test_read_path.py`；`community-mobile/contracts/README.md`、`contracts/v1/demo.json`、`miniprogram/fixtures/demo.json`、`app/assets/demo.json`；小程序 `utils/read_model.js`、`pages/problems/detail.js`、`detail.wxml`、`pages/source/index.js`、`test/evidence_display.test.js`、`test/read_model.test.js`；App `lib/read_path.dart`、`test/widget_test.dart`、`test/live_api_test.dart`，以及本记录和根目录 L44 车道。

## 验收

- 根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：**39 passed**，一条既有 Starlette/httpx 弃用提示。测试 Q-A 仍待核验，E2 为已接纳特例且由 E3 后续撤回、来源为 `source-02`；将事件或问题来源替换为 `javascript:` 后网页不生成可点击的危险链接，但保留原始地址文本。
- 小程序 `node --test`：**76 passed、1 skipped**；16 个 WXML 和 22 个业务 JavaScript 检查通过。测试核对原题/特例/撤回、来源跳转、未知状态和离线特例来源；隔离网站数据经页面模型读回同一证据。微信完整 GUI 编译和真机仍未验。
- App `flutter analyze` 无问题，`flutter test --concurrency=1`：**43 passed、1 skipped**；含事件语义、特例来源打开/返回和离线来源样例。根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同一合成账号、数据库和 102#3，Q-A 保持 `pending_verification`。
- 在两个独立临时测试库执行 `uv run --locked python -m site_app.export_contract`，共用、小程序、App 三份样例 SHA-256 均为 `DA35037E9E853BBA7254A7637CC5FFFB26384C9B0CFD40A3505FACD7450132C4`，两次结果一致；没有写正式研究库。
- 隔离 Chromium 在 360×780 视口打开 Q-A，页面宽与视口均为 360，能够读到 E2 特例、已接纳和 E3 后续撤回；点击 E2 的特例来源打开 `source-02`，浏览器返回 Q-A。控制台有既有 `/favicon.ico` 404；浏览器使用独立临时会话且已关闭。
- `app/android` 使用 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**。APK 196,951,826 字节，SHA-256 `5B16D9553CD3C48FB9B6A7230FCD7CDBB23DF5D60C252991789177486F6BF6C0`，目标为 Android 模拟器宿主机 `http://10.0.2.2:8000`。
- Android 35 AVD 安装最终 APK 并连接独立合成网站；Q-A 展示总体待核验、事件状态解释、E2 特例/已接纳/由 E3 更正及 source-02。系统可访问树包含事件范围、状态和更正文本；点击特例来源后看到第 1 节，返回仍在 Q-A 的 E2。AVD 与专用服务已关闭；实体 Android、TalkBack 实际朗读和 iOS/Mac 未验。

## 同步

上述源码、契约、夹具、测试与本记录逐项哈希核对后同步至独立 `community-local-baseline`；提交号见 L44 车道。仅本机提交，未推送或修改服务器检出、正式研究库。
