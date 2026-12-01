# L143：Flutter 专题与搜索回到顶部（2026-11-28）

## 修改

- 对照 `community-design/research/App共用功能与任务清单.md` 的 F04，发现原有搜索/专题返回定位已实现，但计划中的回顶入口遗漏；本轮补齐。
- `app/lib/read_path.dart`：专题讨论和搜索结果向下滚动超过阈值时显示带“回到顶部”提示的按钮，点击滚动至开头并清除旧定位；搜索词与范围不变。按钮不在顶部或加载时显示。
- `app/test/community_position_test.dart`、`app/test/search_position_test.dart`：验证按钮出现/消失、回到正确开头及系统恢复状态时不会回到旧位置。更新 App README、Mac 交接和跨端验收页。

## 环境与验收

- Windows，根目录 `. .\enter-community-env.ps1`，Flutter 3.50.1 / Dart 3.14、Node 22 和 Python 3.12；仅本机合成演示及隔离测试数据。
- 本轮新增回顶专项：2 passed。`flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：255 passed、2 项联合验收另跑通过；`flutter --no-version-check analyze --no-pub`：No issues found。小程序 `node --test test/*.test.js`：350 passed、1 项需显式启用的测试跳过。
- 网站目录 `uv run --locked pytest -q`：216 passed、1 条 Starlette 测试客户端依赖弃用警告。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验和隔离站 `ok: true`，同一账号、Q-A、102#3、来源及证据撤回结果一致，问题保持待核验。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功；本轮包 `app/build/app/outputs/flutter-apk/app-demo-8999-l143-debug.apk`，SHA-256 `855735A5A63485CA221CBBF12F2A15AE291F7292F344F3221BAC2542304511A7`。原有 `app-debug.apk` 从 L141 备份恢复并确认 SHA-256 `CB00B606C3B6D118B60A3062E55B7E26C2C5B467A9ADCC4556E334D22C5599E4`。
- Android 35 `app01-poc` 只读叠加层、临时 1080×1200：数论专题向下滚动后显示“回到顶部”，点击后看到专题简介和置顶讨论；搜索 `1` 滚动后点击同名按钮，回到输入框且词 `1` 保留。模拟器已核对归属并关闭，原设备持久数据未改。

## 交接

- 实体 Android、iOS 和微信真机仍需相应设备验收，Android 模拟器包的 `10.0.2.2` 不能直接用于实体手机；微信工具统计网络错误仍待排查。
- 原目录、独立 `community-local-baseline/` 和服务器检出不自动同步；本轮源码与记录需人工核对并同步本地快照，不推送或部署。快照号见根目录车道与进度表。
