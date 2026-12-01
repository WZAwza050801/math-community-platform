# L133 专题排序与触底加载

2026-11-27，Windows；Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、微信开发者工具 Nightly 2.01.2601082 游客模式。仅使用隔离合成数据；未上传或发布、未修改服务器及正式研究库。

## 修改

- 小程序 `pages/community/detail.{js,wxml}`、Flutter `app/lib/read_path.dart`：专题支持最近活动和最新发表。切换后清空并重新读取，按返回的 `sort` 校验；游标绑定选中排序，旧请求和旧分页结果不能覆盖新结果，返回页面保留当前排序。离线样例按同一时间字段和编号次序排序。Flutter 增加置顶标识；用户滚动到底时自动请求下一页，同一请求未完成时不重复触发，同时保留手动加载入口。
- 扩展专题单元与界面测试、独立站 `test/participate.test.js`、共用契约和两端 README/Mac 交接。按 F04/M04 卡面，方向折叠和列表锚点恢复尚未完成；实际微信自动返回的超时原因仍未确认。

## 验证

- 小程序 `node --test test/*.test.js`：324 passed、1 skipped；独立合成站改变两条测试讨论的发表/活动时间，验证网站与小程序排序顺序一致及最新排序分页，测试结束恢复。`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- 微信开发者工具实际编译并观察运行进程替换、8999 首页加载；观察到微信 `SdkReport` 连接关闭，Node 退出 2。通过页面方法打开数论并选择“最新发表”，页面状态显示 `new`，渲染层可见两个排序入口；8999 数据两种顺序恰好相同。不是逐项人工点击或真机验收。
- Flutter 全量 `flutter test --no-pub --concurrency=1 --reporter expanded`：217 passed、2 项联合验收按设计跳过；此轮在最终置顶文案与鼠标滚轮修复前启动，部分测试可能运行于修改前代码。最终源码单独执行 `flutter test --no-pub test/community_navigation_test.dart --concurrency=1 --reporter expanded`：18 passed；`flutter analyze --no-pub` 无问题。鼠标滚轮触底测试先复现未加载，修复后通过；触摸拖动重复触底、排序乱序和旧分页回执也有专项断言。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，另跑的两项 Flutter 联验通过，同一合成账号、讨论 102#3、问题 Q-A 与来源一致；撤回总体证据后原题回到 `pending_verification`。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功。新模拟器包 `app/build/app/outputs/flutter-apk/app-demo-8999-l133-debug.apk` 大小 226551250 字节，SHA-256 `98F7D49D7ED4F398D2C40D559FD014E8F708BE522415AF2781CEEFCDAD279BC3`；原 `app-debug.apk` 已恢复并与备份核对 SHA-256，旧演示包未覆盖。
- Android 35 `app01-poc` 以 `-read-only -no-snapshot-save -no-window -port 5558` 临时启动，安装新包并实际点击社区 → 数论 → 最新发表 → 讨论首楼 → 返回，返回后最新排序仍选中，界面显示置顶标识；`/proc/net/tcp` 可见 8999 连接。当前 8999 数据的两种排序相同，真实排序差异由独立站测试验证；触底自动加载由 Flutter 测试验证，未在该少于一页的演示数据上实测。模拟器核对后关闭，`adb devices -l` 无设备。实体 Android、iOS 与 VoiceOver 尚未验证。

## 交接

本轮代码、测试、文档与记录同步独立 `community-local-baseline` 并本地提交；提交号见根目录车道及进度表。根目录车道和进度表、APK 与演示数据库不进入快照。Windows 原目录、快照和服务器检出不会自动同步。
