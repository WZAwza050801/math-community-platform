# L135 跨端搜索范围

2026-11-27，Windows；Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、微信开发者工具 Nightly 2.01.2601082 游客模式。仅使用隔离合成数据；没有上传、公开发布或修改服务器研究库。

## 修改

- 小程序 `miniprogram/pages/search/index.js`、`index.wxml`：加入全部、问题、新闻、讨论范围，切换已有查询时自动重新搜索，分页带原范围；搜索键盘确认等同搜索按钮。返回页面重新读取，同一查询下保留选择；旧请求、错误范围或不同类型的响应不会覆盖当前结果，离线样例按同样类型筛选。
- Flutter `app/lib/read_path.dart`：搜索加入相同范围与键盘动作，分页和返回保留范围，系统恢复同时恢复查询和范围；对错误范围、错误类型或缺少结果数组的响应显示错误，避免误称没有结果。`app/test/search_scope_test.dart` 覆盖乱序、分页、返回、离线样例、恢复与异常响应。
- 更新小程序 `test/search_page.test.js` 和 `test/participate.test.js`、两端 README、Mac 交接及 `contracts/README.md`。后者的隔离网站测试按问题、新闻和讨论比较真实接口的结果与分页；没有修改演示数据库。

## 验证与限制

- 小程序 `node --test --test-reporter=dot test/*.test.js` 全量退出 0；搜索专项 `node --test test/search_page.test.js` 为 8 passed；`wechat-local-check.ps1` 检查 17 WXML、2 WXSS 和 30 JavaScript，错误 0。真实接口范围及分页专项通过。
- 微信 IDE 执行 `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999`：观察到运行进程替换与两条新闻，但采集到 5 条微信 `SdkReport` 连接关闭错误，脚本非零。随后搜索页面通过页面方法对“数论”进行全部及三个范围查询，状态分别返回三种类型与对应单类型，渲染层显示范围按钮和讨论结果。自动导航的 Promise 返回异常但实际已进入搜索页；未称作人工点击或真机验收。
- Flutter `flutter test --no-pub test/search_scope_test.dart --concurrency=1 --reporter expanded`：最终 4 passed；`flutter analyze --no-pub` 无问题。最终源码 `flutter test --no-pub --concurrency=1 --reporter expanded`：226 passed、2 项联合验收按设计跳过并另跑通过。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：隔离合成数据库 `ok: true`，两项 Flutter 联验通过；Q-A 在撤回总体证据后仍为 `pending_verification`。联验发生在最终缺失数组保护前，该保护由后续专项测试覆盖。
- Android 35 `app01-poc` 以只读无快照叠加层先后运行 L135 初版和最终包，实际输入 `Q-A` 后切换问题、新闻、讨论，各自出现对应类型结果；最终包复验确认切换后不再显示前一类型结果。启动后首次自动点击过快未输入成功，等待页面就绪后重试通过；已核对归属并关闭模拟器。Android 实体机未验。
- 最终源码执行 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功，生成 `app/build/app/outputs/flutter-apk/app-demo-8999-l135-final-debug.apk`（226555048 字节，SHA-256 `4E1A002BD930C75D7AADC0EA4C9944E2DB7C50F1E46DDAA910D4FB5622FAAB55`）。原 `app-debug.apk` 已从一致备份恢复并校验。

列表锚点恢复尚未实现，微信自动返回/导航异常仍待调查。正式 AppID、微信真机、Android 实体机、Mac/iOS 和真实凭据分别待验；本轮不代表发布验收。

## 版本

原目录、独立本地 Git 快照和服务器检出不会自动同步。本轮快照提交号以根目录车道与进度表为准；APK、根目录车道及本机合成数据库不进入快照。
