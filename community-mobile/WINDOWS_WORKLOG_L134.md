# L134 专题研究方向折叠

2026-11-27，Windows；Node 22、Flutter 3.50.1 / Dart 3.14.0、微信开发者工具 Nightly 2.01.2601082 游客模式。仅使用本机合成演示数据；未上传、发布或修改服务器及正式研究库。

## 修改

- 小程序 `miniprogram/pages/community/index.js` 和 `index.wxml`：专题按网站返回的公开研究方向显示，点击方向展开或收起；返回重读后保留本页选择，更换数据来源重新展开。已折叠或撤下的条目不能通过旧点击进入，方向名称重复的数据按错误处理。
- Flutter `app/lib/read_path.dart`：目录按同一接口分组，方向默认展开，可折叠；同一页面会话内刷新、切换栏目或从专题返回保留选择，不同服务的选择相互隔离。接口重读时保留原有来源与过期响应核验。
- 更新 `miniprogram/test/community_index.test.js`、`app/test/community_navigation_test.dart` 和两端 README、Mac 交接、验收记录。

## 已完成验证

- `node --test test/*.test.js`：326 passed、1 skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。
- `flutter test --no-pub test/community_navigation_test.dart --concurrency=1 --reporter expanded`：21 passed；`flutter analyze --no-pub`：无问题。测试覆盖折叠后返回、切换栏目、刷新以及切换服务。
- `flutter test --no-pub --concurrency=1 --reporter expanded`：222 passed、2 项联合验收按设计跳过；根目录 `node community-mobile/scripts/joint_acceptance.mjs` 使用隔离数据库运行两项 Flutter 联验，均通过，结果 `ok: true`。同一合成账号、讨论 102#3、问题 Q-A 和来源一致；撤回总体证据后原题回到 `pending_verification`。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功。新包 `app/build/app/outputs/flutter-apk/app-demo-8999-l134-debug.apk`：226552839 字节，SHA-256 `D46652583B0BD7B9542D65EA4AC28B44AEF254432B99E7C375C4923EF648D5D2`；原 `app-debug.apk` 已从一致备份恢复并校验。
- Android 35 的 `app01-poc` 以 `-read-only -no-snapshot-save -no-window -port 5558` 临时启动并安装新包。实际点击社区、收起“代数与数论”、切换新闻后返回，界面仍为收起且“数论”不可见；重新展开后“数论”可见。已核对归属并关闭模拟器，`adb devices -l` 无设备；未进行实体机验收。
- 开发者工具连接 8999 合成演示，`node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999` 观察到运行进程替换和两条新闻；重新连接的日志含 8 条微信 `SdkReport` 连接关闭错误，脚本报告非零，不能当作日志无错误。随后通过页面方法展开、收起“代数与数论”，读取页面状态并检查渲染层列出三个方向；未声称人工点击或真机验收。
- WaterTian `wechat_ide(status)` 本轮返回 0.9.22、项目窗口与服务端口正常、游客 AppID；当前未发现可用的官方内置 MCP。`jiawei686/wechat-dev-mcp` 没有安装配置或小游戏验证，本项目是小程序而非小游戏。自动化导航仍存在此前记录的超时，不能称为完整无人值守闭环。

## 限制与下一步

列表锚点恢复尚未实现，微信自动返回超时仍需调查。正式 AppID、微信真机、Android 实体机以及 Mac/iOS 仍需分别验收。

## 版本

原工作目录、独立本地 Git 快照和服务器检出不会自动同步；本轮同步及提交号以根目录车道与进度表最终记录为准。APK 和本机合成数据库不进入快照。
