# L132 Flutter 专题阅读与跨端置顶核对

2026-11-27，Windows；Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；测试使用隔离合成数据。未上传、发布或修改服务器及正式研究库。

## 修改

- `app/lib/read_path.dart` 的专题目录及详情在返回和恢复前台时重新读取；旧请求、离页及被替换客户端的迟到结果不能覆盖新页面。详情按网站游标手动加载更多，去重；重复游标停止、专题撤下/论坛不可核对/快照过期清空不可再确认的列表。普通分页网络错误保留最近读到的结果并提示。空页仍有后续游标时不误称专题为空；离线样例按选中专题显示对应样例。
- 翻页时，小程序和 Flutter 使用服务端该次返回的置顶列表，已不再公开的置顶项不继续显示；普通旧列表是上次读取的快照，不提供实时撤下推送，打开讨论时会再次核验。
- 新增 `app/test/community_navigation_test.dart`；更新小程序 `pages/community/detail.{js,wxml}`、`test/community_detail.test.js` 与 `test/participate.test.js`。后者在独立合成站的测试数据库中撤下置顶主题、触发真实分页并读回，之后恢复测试记录。
- 更新 App、小程序 README、Mac 交接及本记录。按首版 F04/M04 卡面，方向折叠、最新/活动排序切换、列表锚点恢复仍未完成；Flutter 目前使用手动“加载更多”，触底自动加载待补。

## 已取得的验证

- 小程序全量 `node --test test/*.test.js`：319 passed、1 skipped；其中独立合成站的置顶撤下测试通过。`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。
- 微信工具游客工程实际以 8999 重新编译，运行进程替换并读取 2 条新闻；日志观察到微信 `SdkReport` 连接关闭，Node 退出 2。随后通过页面方法打开数论专题，读到置顶 101 和讨论 102；这不是完整人工点击或真机验收。
- Flutter 专题专项先复现分页、返回和置顶更新缺口；最终 `flutter test --no-pub test/community_navigation_test.dart --concurrency=1 --reporter expanded`：11 passed。`flutter test --no-pub --concurrency=1 --reporter expanded`：210 passed、2 个联合用例按设计跳过；该全量运行在最后两个专项用例及两处仅添加花括号的分析修正之前完成，随后对最终源码执行上述 11 项专项。首次 `flutter analyze --no-pub` 报两处需加花括号，修改后再次运行无问题。
- 工作区根目录运行 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，另跑的两项 Flutter 联验通过，同一合成账号、问题 Q-A、讨论 102 第 3 楼和来源一致；证据撤回后原题状态返回 `pending_verification`。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功。新包 `app/build/app/outputs/flutter-apk/app-demo-8999-l132-debug.apk` 大小 226546722 字节，SHA-256 `E7E9110CFFC487822B6470A5972952E2E0D0AF5C78D917062BC9CA16028B6C11`；原 `app-debug.apk` 从已核对的备份恢复，SHA-256 `CB00B606C3B6D118B60A3062E55B7E26C2C5B467A9ADCC4556E334D22C5599E4`。旧 8999 APK 未覆盖。
- Android 35 `app01-poc` 在设备列表为空后以 `-read-only -no-snapshot-save -no-window -port 5558` 临时启动，安装新包，实际点击社区 → 数论 → 讨论 102 首楼 → 返回专题，看到置顶和普通讨论；`/proc/net/tcp` 可见 8999 连接。首次自动核验错误地要求首楼也显示“定位”文案，实际页面显示“对第 1 楼提出质疑”；按实际页面文本重新核对通过。无登录或发表，按进程和设备名核对后关闭只读模拟器；实体 Android 未验。

## 交接与限制

本轮代码及记录同步独立 `community-local-baseline` 并本地提交，提交号见根目录车道和进度表；根目录车道和进度表、APK、演示数据库和服务器检出不随之同步。实体 Android、微信真机、正式 AppID、真实论坛与 Mac/iOS 均待各自条件。
