# L142：Flutter 系统回收后的阅读恢复（2026-11-28）

## 本轮修改

- `app/lib/read_path.dart`：系统保留 Flutter 恢复状态时，恢复专题排序和专题/搜索的可见对象、来源、已读页数及位置。读取时仍按原专题、查询、排序和服务重新获取公开内容；来源不符时丢弃旧位置，原内容撤下时提示变化，不从恢复数据重现旧正文。专题或搜索之上的讨论页被恢复时，返回父页再核对定位。恢复用页数不超过 1000；无效记录被丢弃。
- 搜索词本来即通过 Flutter 恢复状态保存，本轮的定位记录还包含搜索词、范围、来源、公开对象编号、页数和滚动位置；专题记录包含专题编号、排序、来源、公开讨论编号、页数和位置。记录不含搜索结果正文或登录凭据。系统恢复数据可能被丢弃，本功能不等于跨设备同步、永久书签或手动强制停止后的保证。
- `app/test/community_position_test.dart`、`app/test/search_position_test.dart`：新增跨页重排恢复、讨论页打开时进程恢复后原结果撤下、更换服务隔离及专题排序恢复测试。同步 README、Mac 交接和跨端验收记录。

## 环境与实际结果

- Windows，项目入口 `. .\enter-community-env.ps1`，Flutter 3.50.1 / Dart 3.14、Node 22，仅使用本机合成演示与隔离测试数据库。
- 在 `community-mobile/app` 执行 `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：253 passed、2 项联合验收按设计跳过；该全量测试启动后仅补充两处不改变逻辑的花括号以消除 lint。最终源码的专题、搜索与导航专项共 52 passed，`flutter --no-version-check analyze --no-pub`：No issues found。
- 工作区根目录执行 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过、隔离合成站 `ok: true`；三端同账号、问题 Q-A、102#3 和来源一致，总体证据撤回后问题仍为待核验。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功。最终包 `app/build/app/outputs/flutter-apk/app-demo-8999-l142-final-debug.apk`，SHA-256 `22BCF9E534E58BC06036F5A03C8362A0B8400E1A24BA076E286FD619BAE33629`。原 `app-debug.apk` 已用 L141 备份恢复，SHA-256 仍为 `CB00B606C3B6D118B60A3062E55B7E26C2C5B467A9ADCC4556E334D22C5599E4`。
- 使用最终包，在 Android 35 `app01-poc` 的只读叠加层、临时 1080×1200 下走查。专题滚动至“公开笔记：零点分布”，切到系统主页、等待约 3 秒并执行 `adb shell am kill edu.example.mathcommunity.community_app`：原 PID 2345 消失，重新启动为 PID 3227，原讨论可见。搜索 `1`、滚动后同样回收：PID 3227 消失，重启为 PID 3448，原新闻结果“学院简讯：数论讨论进入第三楼”可见。模拟器验证限单页；跨页、撤下、来源变更及打开讨论时恢复由控件测试覆盖。核对模拟器归属后已关闭，持久设备数据未改。

## 限制与交接

- 不保证系统主动清除恢复状态、用户强制停止或清除应用数据后的列表位置；Android 实体机、iOS/Mac、微信真机和正式身份仍待对应环境验收。模拟器包的 `10.0.2.2` 不能直接供实体手机访问。
- 本轮未改网站和小程序，沿用 L140 小程序 350 passed/1 skipped 与开发工具回执；微信统计请求网络错误仍存在。跨端隔离联合验收重新通过。
- 原目录、独立 `community-local-baseline/` 和服务器检出互不自动同步；本轮源码和记录需人工同步本地快照，不推送或部署。快照编号见根目录车道与进度表。
