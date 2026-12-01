# L164：最新后台独立本机演示（2026-11-28）

## 启动与数据

- 原 8996、8999 的服务进程早于 L156–L161；为不停止既有演示，确认 8995 端口与 `%LOCALAPPDATA%\MathCommunityDemo\demo-8995.sqlite` 均不存在后，用 `community-web/start-demo.ps1 -Port 8995 -PublicHost 127.0.0.1` 启动当前代码。新增 `community-web/start-demo-8995.cmd`，服务关闭后可双击重启并保留本演示数据。访问 `http://127.0.0.1:8995`；启动进程 PID 2940、监听 PID 30652（进程号会变化），只监听本机；停止前重新核对归属。原 8996、8999 未停止或修改，三个数据库互不自动同步。
- 账号 `lin.an@campus.example` / `fixture-password` 为本机合成测试账号。浏览器 Cookie 按主机而非端口隔离，使用其他 `127.0.0.1` 端口可能影响其登录；可用独立浏览器个人资料。演示只允许合成或已授权测试数据，不用于正式个人或研究信息。
- 在新库用合成账号提交“演示：一个尚未编目的合成数学问题”，新问题类型、默认不关联档案，重复请求返回同一个主题 117；独立合成站务审核公开，API 读取 117 第 1 楼。Q-A 前后均为 `pending_verification`，没有将示例或特例当作总体解决。

## 可见演示与验收

- 网页独立浏览器登录合成账号：新主题编辑页可选类型、包含会话校验且问题编号默认留空；公开讨论 117 显示“新问题”。截图 `acceptance/L164/website-compose.png`、`website-new-question.png`。服务 `health/live` 正常，首页 2 条新闻和 10 条热帖，`/api/v1/capabilities` 返回 `topicKind: true`。
- 微信开发工具打开原 `math-community` 游客工程；预先核对仅有 `community.devPort`、无社区账号或草稿后，在“我的”页调用端口输入处理器并实际点击确认，持久端口与运行地址从 8996 改为 8995，再返回新闻首页。首次自动脚本查找确认按钮的位置有误而中止，随后在 IDE 实际确认，未清空数据。重新编译后模拟器实际点击首页示例，显示 117 第 1 楼与“新问题”，截图 `acceptance/L164/wechat-new-question.png`，随后回到 8995 首页；本轮为游客阅读，不代表微信真机或真实 AppID 验收。
- Android 35 `app01-poc -read-only -no-window` 在设备空闲后启动并安装 `app-demo-8995-l164-debug.apk`；首次自动界面树读取因启动未完成返回空节点，随后重读成功，从首页实际点开同一主题 117 第 1 楼，显示相同标题、类型和正文，截图 `acceptance/L164/android-new-question.png`。归属核验后关闭模拟器；这不是实体机验收。
- 小程序受保护编译工具 `community-mobile/scripts/wechat-compile-check.mjs` 增加 8995 白名单，`node --test community-mobile/scripts/wechat-compile-check.test.mjs`：6 passed；仅允许指定的合成演示并保留原有账号、草稿、页面和工程预检。`node .../wechat-compile-check.mjs --compile --demo-port 8995` 实际点编译、观察到运行进程替换并读取两条新闻，但以非零退出：采集到 2 条微信 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，可能含历史或重复日志；不声称所有页面和微信网络无错误。
- Android `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8995` 成功；`app/build/app/outputs/flutter-apk/app-demo-8995-l164-debug.apk` SHA-256 `3EFDC614CE4B8225CC1D25514DF03397358414B86E154278A10C02BBA36C1B3A`。这是模拟器访问本机的地址，不适用于实体手机；原 `app-debug.apk` 已恢复并核对。
- Windows、Python 3.12 / uv.lock、Node 22、Flutter 3.50.1 / pubspec.lock；项目根目录 `. .\enter-community-env.ps1`。本轮未改变网站、微信或 Flutter 业务代码，全量测试沿用 L163：网站 248、小程序 375 passed/1 skipped、Flutter 268 passed/2 跨端联验另跑；此次新增编译工具专项和真实演示走查如上，未把历史全量测试称作本轮重跑。

## 交接

最新演示当前已启动，微信工具已切到 8995；若需旧数据，可在“我的 → 本机演示连接”切回 8996，切换会要求重新登录，旧服务草稿保留，未保存的资料输入会清空。微信申诉 GUI、微信与 Android 实体机、Mac/iOS、正式身份及部署仍待各自条件，统计连接错误仍待核。原工程、本地 Git 快照和服务器检出独立，需逐项同步核验；演示 SQLite 和 APK 不纳入快照，未推送或发布。
