# L116 我的公开主题和审核状态

2026-11-27，Windows、Node 22.23.2、Python 3.12/uv、Flutter 3.50.1；微信开发者工具 Nightly 2.01.2601082 游客项目、基础库 3.18.1。仅合成数据和临时 SQLite；不上传、不发布。

## 问题与修改

小程序和 Flutter 的“我的发表”此前没有打开已公开主题的入口。Flutter 还把所有 `published` 主题显示为“已公开”，即使服务端标记其所在专题不可公开；小程序则对未公开与待审状态直接显示英文值。

- `miniprogram/pages/me/index.js` 和 `index.wxml` 为主题显示中文审核状态；`app/lib/read_path.dart` 同样区分已公开、未公开、待审、退回和撤下。已发表但缺少 `publiclyListed` 的旧回执显示“公开状态待核对”，不猜测公开。小程序本人发表返回格式损坏时显示错误、清除旧列表，不再因新增状态映射而抛错。
- 仅 `state=published` 且 `publiclyListed=true` 的有效主题编号提供查看入口；小程序核对本人当前会话、列表和页面是否仍可见。两端均导航到第 1 楼，目标页重新读取公开接口，撤下或权限变化不展示缓存正文。
- `test/me_replies.test.js`、`server_isolation.test.js` 和 `participate.test.js` 覆盖状态、不可见/伪造目标、离页、切服务、撤下后旧入口及重新读取；Flutter `test/account_draft_navigation_test.dart` 覆盖状态与打开后 404。两个新入口的测试先在旧代码上失败，再通过。

## 验收

- `. .\enter-community-env.ps1` 后 `node --test community-mobile/miniprogram/test/*.test.js`：281 passed、1 skipped；`.\community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- `community-mobile/app` 中 `flutter test --no-pub --concurrency=1`：192 passed、2 跨端用例跳过；新增测试代码仅格式调整后，该项专项复测通过。`flutter analyze --no-pub` 首次发现测试格式提示，调整后 No issues found。
- `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验分别通过；网站、小程序和 Flutter 的同账号、Q-A、102/3 等在隔离数据库一致，特例/撤回状态按证据保留。
- 微信开发者工具在临时 18956 站实际登录合成账号，提交并审核通过合成主题 117；“我的”显示已公开和查看入口，调用页面方法后实际读取同一主题的第 1 楼。测试通过 CDP 调用及读取渲染层，非人工逐次点击；撤下后的小程序接口回读在隔离测试验证。测试结束清除合成会话，恢复 8000，18956 已停止。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功，APK 226,534,070 bytes，SHA-256 `31D3F13988F2689BDBE57E33A52C724259EDF286D98653C9D4CC0B7E315F9664`。原 APK 在系统临时目录 `community-l116-previous-debug.apk` 保留。只读 Android 35 AVD 安装并启动新包，首页显示“已与网站首页对齐”，验收后关闭；没有连接 Android 实体机，未在模拟器上逐项操作新的“我的发表”入口。

## 交接

小程序与 Flutter 原工作目录为 `community-mobile`。本轮 10 个源码、测试、README 和记录文件已同步到 `community-local-baseline` 并校验；服务器检出不自动同步，未推送或发布。真实微信身份、体验版、Android 和微信实体机、Mac/iOS、正式论坛与权限仍需各自条件。
