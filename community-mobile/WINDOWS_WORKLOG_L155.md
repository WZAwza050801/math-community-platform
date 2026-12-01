# L155：独立最新版 8996 演示与实际页面走查（2026-11-28）

## 演示入口

- 确认 8996 端口空闲且 `%LOCALAPPDATA%\MathCommunityDemo\demo-8996.sqlite` 不存在后，使用现有 `community-web/start-demo.ps1 -Port 8996 -PublicHost localhost` 启动独立合成数据库；新增 `community-web/start-demo-8996.cmd` 供服务停下后双击重启。仅本机监听，启动 PowerShell PID 36936、网站监听 PID 35756；原 8999 监听 PID 32784 未停止或更改。进程号会变化，结束前需重新核对。
- 用户访问 `http://localhost:8996`；演示账号 `lin.an@campus.example` / `fixture-password`。同一浏览器的 localhost Cookie 不按端口隔离，8996 与 8999 登录状态可能相互影响；可用不同浏览器个人资料。演示数据不得用于真实个人或研究资料。
- 微信开发者工具 `math-community` 游客工程确认只有 `community.devPort`、无社区账号及草稿后，从“我的 → 本机演示连接”以页面处理器和实际点击确认按钮切到 8996，并点击新闻首页；持久端口与运行时来源均为 8996。切换前为 8999，若需要可从同一入口改回；切换会要求重新登录，旧来源草稿保留在本机。

## 合成数据与实际验收

- 在 8996 使用合成账号发表“演示：一个尚未编目的合成数学问题”，`topicKind=new_question`，两次相同请求均返回主题 117、初始待审；合成站务审核后公开。公开详情返回 117#1、“新问题”、关联问题为空；前后 Q-A 均为 `pending_verification`，没有自动创建档案或推断结论。
- 网站 HTTP：专题与 `/discussions/117?postNumber=1` 均返回 200，包含合成标题及“新问题”。本轮未进行桌面浏览器交互截图。
- 微信游客项目：临时将运行时来源从 8999 指向 8996，以模拟器实际点击首页合成主题，读到讨论 117#1 和“新问题”，截图 `acceptance/L155/wechat-new-question.png`。第一次自动点击超时后重试成功；回退时导航一度未完成，先在旧源重查并清空不可用内容，再对确认无账号草稿的本工程实际编译，最终恢复旧首页；随后通过演示连接入口正式切换到 8996，核对首页有两条新闻及主题 117。临时调试脚本未纳入正式工具。
- Android 35 `app01-poc`：预先确认无设备和端口占用，`-read-only -no-window` 运行隔离叠加层，安装 8996 debug 包，实际点击首页主题 117；讨论第 1 楼显示“新问题”和合成正文，截图 `acceptance/L155/android-new-question.png`。核对模拟器归属及 PID 后关闭，持久 AVD 数据未改。两端这次均为游客阅读；同一合成账号跨端 API 联验见 L154，并非本轮三端真实登录。

## 工具与限制

- 本轮只读状态检查：WaterTian `wechat-devtools-mcp` 0.9.22 可用，识别本项目、微信自带 CLI 和已开启的服务端口；当前未检测到可用的官方内置 MCP。`jiawei686/wechat-dev-mcp` 尚未安装配置，本项目为小程序而非小游戏，小游戏能力未验。WaterTian automator 自动连接与完整无人值守循环仍未证实。
- 小程序受保护编译检查扩展到已登记的 8996，`node --test community-mobile/scripts/wechat-compile-check.test.mjs`：6 passed；在 8996 运行 `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8996` 实际点击编译、运行进程更新且读取两条新闻，脚本非零退出：采集到 4 条微信 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，可能为历史或重复日志。无证据证明所有页面、微信网络或真机无错。
- Android `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8996` 成功；`app/build/app/outputs/flutter-apk/app-demo-8996-l155-debug.apk` 的 SHA-256 为 `3D6FF1863FC69E10FBF4B204C22A17D724CD32D1D59FBB83434BB990EEEAF7BD`，原 `app-debug.apk` 已恢复。此地址只供 Android 模拟器连接开发机，实体手机需另行配置可访问服务。
- 本轮未更改网站、小程序或 Flutter 业务代码，全量测试沿用 L151 网站 226 passed、L152 小程序 368 passed/1 skipped、L154 Flutter 262 passed/2 联验另跑。真实微信、Android 真机、iOS、正式 AppID 与服务尚未验收；该演示不是正式发布。

## 版本与后续

- 原工程、本地 Git 快照和服务器检出不会自动同步；本轮启动脚本、工具、截图与记录人工核对后同步本地快照，演示数据库和 APK 不纳入快照。未推送或部署；快照号见根目录车道登记。
- 后续继续逐项核对真实用户核心流程，在条件具备时验收设备和正式平台；不要把合成问题当作已核验或真实研究结论。
