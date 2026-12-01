# L48 Flutter 原楼与返回复核

日期：2026-11-26。Windows，Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、Node 22.23.2；自动化用合成数据。

## 修改

- App 从讨论进入问题时，若网站仍确认该问题与主题关联，返回入口显示实际访问的楼层，而不是固定选择档案中第一条关联楼层。其他关联楼层用“查看相关讨论”区分；无效关联不冒称来路。
- 从其他页面返回讨论，或 App 恢复前台时，讨论页重新读取公开状态；较早的请求不能覆盖较新的撤下或错误结果。目标楼层不存在或撤下时，不再提供从该楼进入问题的入口。保留既有回复草稿和系统恢复结构。
- 修改 `community-mobile/app/lib/read_path.dart`、`app/test/widget_test.dart` 和本记录，并更新根车道及进度总表。

## 验收

- 根目录 `. .\enter-community-env.ps1`。App 目录执行 `flutter analyze`：无问题；`flutter test --concurrency=1`：**47 passed、1 skipped**。新增测试在旧代码先失败，覆盖 102#4 → Q-A → source-02 后返回第 4 楼、楼层撤下后的重读、不相关来路、迟到响应及前后台恢复；既有进程恢复和回复测试通过。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，网站、小程序客户端和 Flutter 使用同一合成账号、问题及楼层，双向写入后 Q-A 仍待核验。常规测试的联验项单独由脚本运行。
- Android debug 使用 App README 记录的 Flutter/Pub 镜像以及 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle` 成功；APK 196,951,826 字节，SHA-256 `999F9757786BFD2A8C781ACB4FEB99CDC162301133ED6154918FABC197A145C5`，模拟器 origin `http://10.0.2.2:8000`。
- Android 35 `app01-poc` AVD 安装新 APK，以只读方式连接既有本地合成演示服务，实际走通新闻 → 102#3 → Q-A → source-01 → Q-A → 102#3；服务日志显示进入和返回时各读取一次 `102?postNumber=3`。专用 AVD 已关闭，用户演示服务保留。第 4 楼与撤下状态由控件测试覆盖，未在 AVD 修改用户演示数据；实体 Android、真实 TalkBack 和 iOS/Mac 仍待验。
- 本轮未修改网站和小程序代码；最近回执见 L47、L46。本任务只给讨论页增加返回复核，其他阅读详情页的返回复核需要另行检查。

## 同步

源码、测试和本记录逐项核对后同步独立 `community-local-baseline`，提交号见 L48 车道；未推送，服务器检出与正式研究库未改。原工程和本地快照不会自动同步。
