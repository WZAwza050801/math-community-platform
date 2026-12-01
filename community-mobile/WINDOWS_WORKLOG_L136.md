# L136 小程序搜索返回定位

2026-11-27，Windows；Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、微信开发者工具 Nightly 2.01.2601082 游客模式。仅使用隔离测试数据与 8999 本机合成演示，没有上传、发布或修改服务器研究库。

## 修改

- `miniprogram/pages/search/index.js`、`index.wxml`：打开搜索结果前测量并记录首个可见结果的类型与编号；测量失败或 250 毫秒无回执时退回所点击结果，避免阻断导航。测量迟到时先核对页面、查询和数据来源，重复回调不会重复导航。
- 返回时重新读取搜索结果，最多重读此前已经加载的页数，再根据类型和编号定位；相同编号的不同类型有各自的渲染标识。结果撤下、排序改变超出已读页或中途网络失败时不定位其他结果，显示提示；失败时保留本次成功核验的结果与可继续加载的游标。切换数据来源时不使用旧位置。
- 更新 `miniprogram/test/search_page.test.js`、小程序 README、验收记录和本日志。当前只覆盖通过搜索结果进入内容再返回，不承诺应用重启或前后台切换后恢复位置。

## 验证

- `node --test test/search_page.test.js`：15 passed，覆盖可见行与点击行不同、跨页重排、撤下、相同编号不同类型、跨服务、重读中断、迟到回调及测量超时。`node --test test/*.test.js`：337 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs` 使用隔离合成数据库返回 `ok: true`，两项 Flutter 联验通过，同一合成账号、讨论 102#3、问题 Q-A 与来源一致；总体证据撤回后 Q-A 保持 `pending_verification`。
- 微信开发者工具执行 `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999`，观察到运行进程替换和两条新闻；日志包含 10 条微信 `SdkReport` 连接关闭错误，脚本非零。之后使用页面方法搜索“数论”，再通过模拟器渲染层鼠标事件点击第一项，观察到 Q-A 详情及搜索页中保存的 Q-A 位置标识。自动调用返回后只观察到新闻首页，未在实际开发者工具里证实回到搜索页和定位；跨页定位目前仅有逻辑测试，微信真机和人工完整路径仍待验。

## 下一步与版本

继续排查微信开发者工具的返回异常；实现专题列表和 Flutter 搜索/专题的返回位置。正式 AppID、微信真机、Android 实体机与 Mac/iOS 仍需各自验收。原目录、独立本地 Git 快照及服务器检出不会自动同步；本轮快照号见根目录车道与进度表。APK 和演示数据库不进入快照。
