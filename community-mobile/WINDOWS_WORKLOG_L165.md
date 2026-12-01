# L165：引用摘录与原楼版本（2026-11-28）

## 发现与修改

- 原公开引用仅检查原楼是否存在、公开和未撤下；如果正文后来变化，其他回复仍可能展示当时保存的旧摘录，甚至不再属于当前原文。这也会让未来实现作者更正时留下误导性引用。
- `community-web/site_app/db.py` 为帖子增加可空 `quote_source_version`，旧库启动时幂等迁移，不猜测历史版本；`writes.py` 在同一写事务验证引用并记录当时原楼版本。`read_api.py` 读取时同时核验原楼权限、版本和摘录是否仍属于当前原文：版本变化或摘录消失时返回 `sourceChanged: true`、空摘录；旧引用没有版本且摘录仍匹配时返回 `sourceUnverified: true`、空摘录。原楼仍公开时保留可点击目标；原楼不可公开时沿用原先的不可用处理。旧摘录留在数据库，没有通过公开 API 或界面输出。
- 网页 `templates/discussion.html`、小程序 `utils/read_model.js` 和 `pages/discussion/detail.wxml`、Flutter `lib/read_path.dart` 分别显示“原楼内容已变化”或“原引用版本无法核对”，并隐藏旧摘录；移动端即使收到同时带旧摘录和标记的异常响应也不展示。更新对应测试、三端 README、共享契约、Mac 交接、验收和进度。
- 旧引用无法证明引用时的版本，升级后其摘录默认隐藏，但保留原楼链接和数据库原记录，不能声称其内容一定曾被更正。接入真实论坛必须确认正文变更会递增原楼版本；如果上游不递增且仍含原摘录，无法只凭片段判断语境是否变化。

## 验证

- Windows；根目录 `. .\enter-community-env.ps1`，Python 3.12 / uv.lock、Node 22、Flutter 3.50.1 / pubspec.lock。网站最终 `uv run --locked pytest -q`：252 passed、1 条既有 Starlette 弃用警告；`tests/test_quote_permissions.py` 最终 10 passed，覆盖跨专题、撤下、版本变化但摘录仍存在、摘录消失、旧引用、旧库迁移与数据保留。
- 小程序最终 `node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js`：377 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。开发者工具 8995 游客工程受保护重新编译，运行进程替换并读取两条新闻，但脚本非零退出，采集到 6 条微信 `SdkReport` 连接关闭，可能含历史或重复，不能证明所有页面或真机无错。
- Flutter 最终 `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：270 passed、2 跨端用例跳过；先前全量运行时源码仍在修改，旧引用专项有 1 项失败，最终固定代码后整套重跑通过。`test/quote_navigation_test.dart` 最终 5 passed，`flutter --no-version-check analyze --no-pub` 无问题。
- `node community-mobile/scripts/joint_acceptance.mjs` 在独立合成数据库返回 `ok: true`，另跑的两项 Flutter 联验通过，核对账号、102#3、Q-A、来源和问题证据状态；不把新引用变化 GUI 误称三端真实设备联验。
- 使用 127.0.0.1:18965 与独立合成库，创建 102#12 引用 101#1，随后在隔离数据库修改原楼语境并递增版本，保留相同摘录字样；API 隐藏摘录并保持 Q-A 待核验。独立浏览器显示“原楼内容已变化”，实际点击回到 101#1 并读取新正文，截图 `acceptance/L165/website-changed-quote.png`。另将该引用版本置空模拟旧数据，浏览器显示无法核对并可点回原楼，截图 `website-legacy-quote.png`。
- 微信开发工具在确认新闻首页、游客工程、仅有 8995 演示端口且无社区账号/草稿后，临时访问同一隔离服务。先一次误点了另一条主题并恢复；再次打开 102#12，调用页面滚动并实际点击旧引用，显示无法核对且到达 101#1，截图 `acceptance/L165/wechat-legacy-quote.png`。自动返回首页未在等待期完成；重新读取原演示后在无账号草稿的条件下点击编译，脚本早于初始化退出，随后只读核实已恢复 8995 新闻首页和两条新闻。没有清理用户缓存。
- Android `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8995` 最终成功，`app/build/app/outputs/flutter-apk/app-demo-8995-l165-debug.apk` SHA-256 `C24797B9A2C919824F75E880CC0D18EC79E895F3CB986ECDE9B87F37514E26D0`，原 `app-debug.apk` 已恢复并校验。本轮 Android 引用界面以 widget 测试验证，未将该 APK 安装到设备；该地址仅供模拟器。

## 限制与交接

- 作者对公开楼层直接编辑、更正及其审核和历史流程仍未实现；本轮只完成更正前必须具备的引用保护。问题档案把论坛楼层作为证据时还需设计版本绑定和证据变更后的重新核验，不能只凭本轮引用保护推断结论有效或已解决。
- 现有 8995 演示运行的是本轮之前的后台，尚无版本标记，必须在保存使用者工作后重启并迁移数据库；新移动代码配旧后台不能提供完整保护。旧的 Android、微信客户端也不会显示新提示，虽在新版后台上收到空摘录但需更新客户端。真机、正式论坛与凭据、Mac/iOS、正式发布均待相应条件。
- 原工程、本地 Git 快照、服务器检出互不自动同步；本轮源码、测试、记录和截图逐项核对后同步独立本地快照，临时数据库和 APK 不纳入；未推送或发布。快照号见根目录车道。
