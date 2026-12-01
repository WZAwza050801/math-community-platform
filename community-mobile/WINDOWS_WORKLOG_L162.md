# L162：移动端申诉结果可见性（2026-11-28）

## 问题与修改

- Android 35 模拟器连接独立合成服务：同一账号对已有申诉再次填写理由并提交后，原实现的提示出现在“我的”页顶部，提交位置看不到结果；表单在长页面中部。微信“我的”页同类提示位于页面末尾，存在同样的布局风险，未把静态检查当作真实 GUI 复现。
- `app/lib/read_path.dart` 和 `miniprogram/pages/me/index.{js,wxml}` 将申诉结果显示在申诉输入框与提交入口之间；新提交、已有申诉、失败或回执未确认均在附近提示。编辑决定、理由或选择另一决定时清除旧申诉提示；开始新请求时不保留旧回执。账号切换清除私人状态。其它页面级提示继续使用原位置。
- 增强 `app/test/private_operation_race_test.dart` 和 `miniprogram/test/me_session.test.js`，覆盖重复时可见反馈、保留输入、编辑清除和不确定回执。同步两端 README、`app/MAC_HANDOFF.md`、跨端验收、进度总表及本记录。

## 实际验收

- Windows；Python 3.12 / uv.lock、Node 22、Flutter 3.50.1 / pubspec.lock；项目根目录 `. .\enter-community-env.ps1`。临时独立服务为 `127.0.0.1:18962`，新建系统临时目录 SQLite，仅合成账号与数据；现有 8996/8999 服务和数据库未更改。
- Android 35 `app01-poc` 用 `-read-only -no-window` 叠加层，安装本轮 debug 包，使用合成用户 `qiao.bei@outside.example` 查看讨论 102 第 2 楼相关处理，选择原处理决定并提交不同理由。实际界面同时显示理由及“已有申诉，本次理由未另行提交”；`acceptance/L162/android-duplicate-appeal.png` 为模拟器截图。SQLite 核对仅有原有一条申诉且原理由未被覆盖，模拟器归属核验后关闭。截图反映最终源码中展示与保留行为；随后补充了开始新请求清除旧提示。
- 微信小程序全量 `node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js`：374 passed、1 skipped；随后完善旧提示清理，最终 `me_session.test.js` 22 passed；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。游客工程在 8996 受保护重新编译，运行进程替换并读到 2 条新闻；检查非零退出，采集到 4 条微信统计请求 `ERR_CONNECTION_CLOSED`，可能含历史和重复。不能由此证明全部页面或真机无错误。
- 两次调用页面处理器试图以合成账号在微信模拟器走查申诉，登录取得合成会话后导航未在等待期内完成，未到达申诉操作；因此本轮不宣称微信 GUI 申诉已验。两次分别检查唯一测试账号、无草稿后只移除测试会话，恢复游客首页和 8996，现有社区缓存未清空。正常人工点击登录此前的独立验收见 L111，此次自动导航失败原因未确认。
- Android `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8996` 成功：`app/build/app/outputs/flutter-apk/app-demo-8996-l162-debug.apk` SHA-256 `7BB6D37D85BF9BBEDD72B4718BF8B8D42864CC7759411C21AE8A3D8893651606`；只供模拟器访问本机，最终包未单独安装复验。原 `app-debug.apk` 已恢复并核对哈希。指向隔离站的验收包已安装但仅能访问临时服务，且截图后源码补充了开始新请求清除旧提示。
- Flutter `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：267 passed / 2 跳过；全量执行期间补充了开始新请求清除旧提示，最终 `flutter --no-version-check test --no-pub test/private_operation_race_test.dart --reporter expanded` 19 passed；最终 `flutter --no-version-check analyze --no-pub` 无问题。此轮没有改网站业务代码，网站全量沿用 L161 的 247 passed。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验通过，隔离数据库核对同一账号、102#3、Q-A 与 source-01；同题重复申诉回执、证据撤回后问题状态和各端读取均通过。这是接口联验，不等于微信 GUI 本轮已验。

## 限制与交接

- 实际截图中原有申诉状态直接显示 `open`；网站、微信和 App 对其他状态也存在类似原始值显示，下一步应统一中文显示并保留未知状态的明确提示。本轮未更改状态值或服务规则。
- 微信真机、正式 AppID 与登录、Android 真机、Mac/iOS 和正式论坛/邮件待相应条件；如何补充已有申诉理由属于产品决策。当前 8996/8999 后端进程早于 L156–L161，未重启；先保全正在使用的数据再重新加载后台。
- 原工程、本地 Git 快照与服务器检出相互独立，不自动同步；本轮代码和记录需逐项核对后同步本地快照，APK 和临时数据库不纳入。未向 GitHub 推送或公开发布。
