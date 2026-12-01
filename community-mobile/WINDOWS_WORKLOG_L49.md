# L49 Flutter 详情页公开状态复核

日期：2026-11-26。Windows，Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、Node 22.23.2；测试使用合成数据。

## 修改

- 新闻、问题和来源详情页在从下一页返回或应用恢复前台时，重新读取网站的公开状态；较旧请求迟到时不会覆盖更新的撤下或错误结果。读取期间清除旧内容，避免把缓存当成当前公开内容。
- 复用详情页生命周期逻辑，不改变离线夹具、账号、投稿草稿或问题核验规则。修改 `community-mobile/app/lib/read_path.dart`、`app/test/widget_test.dart` 和本记录；根车道与进度总表同步更新。

## 验收

- 根目录 `. .\enter-community-env.ps1`；App 目录 `flutter analyze` 无问题，`flutter test --concurrency=1`：**52 passed、1 skipped**。问题从来源返回后撤下的回归先在旧代码失败；新增新闻从问题返回后撤下，以及新闻、问题、来源各自前后台恢复中迟到响应不能恢复旧内容的测试。既有状态恢复、楼层与投稿测试通过。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；常规 Flutter 测试中跳过的跨端项在该脚本中单独执行，同一合成账号和数据库的 Q-A 仍待核验。
- 按 App README 配置 Flutter/Pub 镜像，`gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle` 加模拟器 origin 参数：**BUILD SUCCESSFUL**。APK 196,951,826 字节，SHA-256 `346D5506CF50A843502E6F077864AA4D3D9EC0EF224272F78825BC7ABA0549A4`。
- Android 35 `app01-poc` AVD 安装新 APK，只读连接既有本机合成演示站，实际点击新闻 → Q-A → source-01 → 返回 Q-A → 返回新闻；服务日志显示问题和新闻在返回时分别被再次读取。模拟器已关闭，用户演示服务保留。撤下与迟到响应通过受控测试模拟，未修改演示数据库；实体 Android、iOS/Mac 和真实 TalkBack 仍待验。
- 本轮未改网站、小程序业务代码；最近回执见 L47、L46。专题和搜索等其他页面未在本次加入同样的返回复核，需另行核查。

## 同步

源码、测试和本记录逐项核对后同步独立 `community-local-baseline`，提交号见 L49 车道；原工程与快照不自动同步。仅本机提交，未推送，服务器检出与正式研究库未改。
