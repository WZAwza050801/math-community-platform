# 跨端首版进度

2026-11-24。车道 L9。环境是本机 Windows。身份后端是 `local-demo`，不是 Discourse。

## 已在本机跑过

| 检查 | 结果 |
| --- | --- |
| `uv run pytest -q` | 18 passed |
| `node --test test/read_path.test.js` | 4 passed |
| 浏览器阅读路径 | 首页新闻 → 102 第 3 楼 → Q-A（待核验，2024 只记年份）→ 来源 → 回到 `#post-3` |
| 搜索「数论」 | 第一条是问题 Q-A |
| 空专题、撤下新闻 | 有出口；撤下页没有原标题 |
| 360 CSS 像素 | 整页 `scrollWidth` 360；长矩阵在公式容器内，容器 `scrollWidth` 2090、`clientWidth` 319 |

十大热帖顺序：102、101、103、104、105、106、107、108、109、110。小程序夹具与网站导出是同一份 `demo.json`。

## 卡片

已用测试或浏览器核对的部分：W02、W03、W04 的阅读壳、W09–W14 的演示路径，以及 W16、W18–W20、W23–W27、W29 的接口。并发审核只产生一个公开主题。举报本身不改分。原处理人不能复核。特例核验不把 Q-A 标成已解决。

尚未验证，不能当成完成：

- W05、W06、W15、W21、W32：没有 Discourse 测试实例、插件权限和邮件投递。
- W31、W38–W40：没有可公开的真实批次、学院试用授权和正式域名。
- W33 在这份 11/24 状态记录时尚缺 768/1440 与完整键盘走查；L12 已于 11/25 补验，详见本文末尾。
- W34–W37：没有预发布主机和备份演练。
- M07：微信开发者工具未安装，只有 Node 测试。
- M08–M20：没有 AppID、HTTPS 域名和真机。
- F01–F14、I01–I12、D01–D12：没有 Flutter SDK、Android SDK、Mac / Xcode 和真机。

## 需要负责人定的事

1. 社区代码要不要新建一个 **私有** GitHub 仓库。现有仓库是研究库和别的项目，工作区根目录本身不是 git 仓库。未得到确认前，不推送、不公开。
2. 测试论坛、校内邮箱域名、微信 AppID、Apple 团队和 Android 签名由谁提供。

## 2026-11-24 21:40 这一轮

- 作者「我的发表」：可见性不是 public，或状态不是 published 时，标签改为「未公开」或其他状态，不再链到公开讨论页。新增 `test_hidden_post_is_not_called_public`。
- 小程序阅读页改成青色导航、灰底、白列表、热帖名次和楼层号，数据仍是 `contracts/v1/demo.json`。
- `uv run pytest -q`：21 passed。
- `node --test`（小程序目录）：4 passed，1 skipped。跳过的是对照正在运行站点的热帖顺序；该站点里已有审核通过的 117，前十名不再等于干净夹具。夹具测试仍断言 102、101、103、104、105、106、107、108、109、110，以及 102 第 3 楼和 Q-A。
- 未跑、不能记通过：微信开发者工具、Flutter、Android SDK、Mac / Xcode、Discourse、真机。

## 2026-11-24 22:20 这一轮

磁盘上的 `community-web/` 与 `community-mobile/` 曾消失。已按车道 L9 的会话记录恢复源码，并重新导出 `contracts/v1/demo.json`。

- `uv run pytest -q`：21 passed。
- `node --test test/read_path.test.js test/client_state.test.js test/participate.test.js`：通过。其中 `participate.test.js` 自起隔离站点，核到同一 `user-a`、问题 `Q-A` 仍为待核验、讨论 102 第 3 楼可被引用质疑；注册验证、退回修订、举报不改分、原处理人不能复核、公开资料不含扣分理由。
- 小程序新增登录、验证、发表证明、引用质疑、修订、举报、本人风评和申诉页面。这些页面还没有在微信开发者工具里点过。
- App 仍没有 Flutter 工程。共用请求逻辑与小程序是同一份 `utils/client.js`。
- 浏览器打开隔离站点 `http://127.0.0.1:8020`：首页新闻进入 `news-demo-01`，再进讨论 `102#post-3`，问题 Q-A 显示「当前状态待核验」、2024 只记年份，来源 `source-01` 能回到第 3 楼。搜索「数论」第一条是「紧性条件下的数论极值」。用 `lin.an@campus.example` 登录后进入「我的」，可见发表证明、我的发表、风评与申诉。

## 2026-11-24 22:29 这一轮

- 新闻来稿：会员投稿、编辑手稿、来源线索都进草稿；同一来源地址只保留一条；来源超时不改已有草稿；编辑把稿件关联 Q-A 和 102 第 3 楼后再发布。`uv run pytest -q`：22 passed。
- 小程序阅读页改为请求同一网站接口。站点不可用时显示错误和重试，不再把夹具当成实时数据。`node --test test/read_model.test.js` 对照隔离站点，首页热帖、102 第 3 楼、Q-A、来源和「数论」搜索与网站一致。
- 隔离站点进程随后退出。已重新启动。新闻编辑 `e@campus.example` 打开 `/staff/news`，能看到草稿表单，字段包括问题编号、讨论编号和楼层。
- 档案编辑页 `/staff/problems`。`r@campus.example` 在浏览器给 Q-B 记入「浏览器上的例外说明」后，公开页 Q-A 仍是「当前状态待核验」，时间线多了一条 2026 的特例。`uv run pytest -q`：23 passed。
- 本机仍没有 Flutter / Dart。winget 里没有官方 Flutter SDK，iOS/Android 工程继续空着。Google 上的 Flutter 3.50.1 安装包两次都在 TLS 握手失败，错误是 `curl: (35) schannel: failed to receive handshake`。
- 已验证会员可以从「我的」进入 `/account/news` 投稿。稿件进入编辑草稿，首页不出现标题。`test_member_news_submission_stays_in_editor_queue` 通过。小程序对应页面是 `pages/news/submit`。浏览器在 `http://127.0.0.1:8022` 用林安提交后得到稿件 `news-340922`，首页没有「浏览器投稿简讯」。
- App 账号已接同一接口。「我的」可登录并发表证明。隔离测试里网页和 App 都得到 `user-a`，同一 `intentId` 只产生一个待审主题，乔北对 102 第 3 楼的质疑引用原楼。`flutter test` 当时 4 项通过。仍无 Android SDK、Mac / Xcode 和真机，不能安装。

## 2026-11-24 23:20 这一轮

- 本机 Flutter 在 `D:\flutter`：Flutter 3.50.1、Dart 3.14.0。`community-mobile/app` 里 `flutter test --concurrency=1`：4 passed。其中 3 项是夹具阅读路径（新闻 → 102 第 3 楼 → Q-A → 来源 → 回原楼；搜索「数论」；空专题和撤下讨论）。
- 另 1 项自起隔离站点。网页和 App 都是 `user-a`；同一证明标识只产生一个待审主题；乔北引用 102 第 3 楼，摘录含「仍需紧性假设」；Q-A 仍是 `pending_verification`。林安举报第 2 楼后 `pointsChanged` 为 false，乔北净分仍是 10。`s1` 扣 3 分后净分 7，公开资料 `/api/v1/users/qiao-bei` 不含「App 隔离扣分理由-仅本人」。乔北申诉后，`s1` 复核得到 403，`s2` 撤销后净分回到 10。
- App 屏幕上已有登录、发表证明、引用质疑和「本人风评」。举报和申诉这一轮只在接口测试里走过，还没有单独的举报页和申诉页。
- 仍不能记完成：没有 Android SDK，不能装 APK；这台 Windows 上也不能跑 iOS 模拟器、签名或 TestFlight。微信开发者工具、AppID、Discourse、真实邮件、商店提交和公开发布都还没有。

## 2026-11-24 23:45 这一轮

- 屏蔽只改个人流。乔北屏蔽林安后，`/api/v1/me/feed` 不再包含讨论 102；匿名打开 `/api/v1/discussions/102` 仍是 200。解除屏蔽后 102 回来。新注册账号的个人流仍能看到 102，不继承别人的屏蔽。不能屏蔽自己。
- 退出只删当前会话，`accountClosed` 为 false，另一台登录仍能读 `/api/v1/me`。注销要重填密码，并原样输入「注销社区账号」。一次注销作废该账号在网页、小程序和 App 上的全部会话；再用另一个请求标识提交，回执编号不变，`duplicate` 为 true。注销后不能登录。另一个账号不受影响。已公开讨论仍在。回执不含邮箱。当前身份后端没有微信绑定，回执里 `wechatUnbindOnly` 为 false。支持地址是 `support@campus.example`，演示环境不发信。
- 网页讨论楼把「提交举报」和「屏蔽作者」分开；「我的」里「退出这一台设备」和「注销社区账号」是两个入口。小程序讨论页和「我的」同样分开。App 讨论页有举报和屏蔽，账号页有退出和注销。
- `uv run pytest -q tests/test_governance.py tests/test_html_flow.py tests/test_read_path.py`：27 passed。小程序 `node --test`：12 passed。`flutter test --concurrency=1`：6 passed。
- 仍不能记完成：没有 Android SDK、Mac / Xcode、微信开发者工具、AppID、Discourse、真实邮件、商店提交和公开发布。

## 2026-11-25 00:20 这一轮

- W08 公开档案批次：`python -m site_app.archive.importer dry-run|apply|rollback`。同一内容重放不增记录；候选写到一半失败时旧批次仍可读；新批次切换后再按批号回退。撤下标题不出现在公开列表。同题两张卡映射到 Q-A，孤立卡只记隔离原因。`pytest -k w08` 通过。
- W17 账号资料与通知：改昵称/简介/方向/校内标识后，另一账号只看见公开项。乔北引用林安第 3 楼后，林安收件箱有未读通知；标已读后重开仍是已读。待审主题不进公开贡献。网页有 `/account/profile`、`/account/notifications`、`/users/{handle}`。小程序和 App 的「我的」也能改资料、读通知。
- 全量：`uv run pytest -q` 29 passed；小程序 `node --test` 12 passed；`flutter test --concurrency=1` 6 passed。
- 仍缺：Android SDK、Mac / Xcode、微信开发者工具与 AppID、Discourse、真实邮件、商店提交、公开发布。

## 2026-11-25 00:25 这一轮

- 浏览器隔离 `http://127.0.0.1:8023`（库 `var/w17-browser.sqlite`）：林安把昵称改成「林安浏览器名」，公开页可见；乔北引用第 3 楼后通知未读→标已读→链到 `#post-12`；重开仍是已读。
- 讨论页「赞同这一楼」：访客看不见按钮；登录后可见。对 102 第 3 楼点赞后 HTML 为「赞同 1」，`/api/v1/discussions/102` 的 `likeCount` 同为 1。`test_discussion_separates_report_block_logout_and_closure` 与 `test_w20_quote_and_like` 通过。
- Mac / iOS 交接写在 `community-mobile/app/MAC_HANDOFF.md`：要拷的目录、启动顺序、先验收什么、以及 Android/微信/Discourse 仍不依赖 Mac。
- 小程序讨论页与 App `DiscussionPage` 补上「赞同这一楼」；`participate.test.js` 核到第 3 楼 `likeCount=1`；App widget 测到 `POST …/like`。
- 网站 `uv run pytest -q`：29 passed。
- 仍缺：Android SDK、Mac 上真跑 iOS、微信开发者工具与 AppID、Discourse、真实邮件、商店提交、公开发布。目标未完成。

## 2026-11-25 00:35 这一轮

- App「我的」补上风评明细与独立申诉入口；widget 测到 `GET /api/v1/me/reputation` 与 `POST /api/v1/me/appeals`。`flutter test --concurrency=1`：6 passed。
- 本机装好 Android cmdline-tools / platform 35–36 / build-tools；`flutter config --android-sdk` 指向 `%LOCALAPPDATA%\Android\Sdk`。`flutter doctor` 的 Android toolchain 已通过。
- debug APK：路径含中文需 `android.overridePathCheck=true`；`main.dart` 补上 `material.dart` 导入。`flutter build apk --debug` 成功，产物 `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`。
- 仍缺：真机装机与联调、Mac 上 iOS、微信开发者工具与 AppID、Discourse、真实邮件、商店提交、公开发布。目标未完成。

## 2026-11-25 01:10 这一轮

- App 夹具改为 `assets/demo.json`（`DemoBundle.loadAsset`），APK/桌面不再依赖仓库相对路径。
- 有 API 时首页读 `/api/v1/home`、讨论页读网站楼层（F08 方向）；无 API 仍用夹具。`flutter test --concurrency=1`：6 passed。
- 三端启动与缺口写在 `community-mobile/ACCEPTANCE.md`。目标未完成。

## 2026-11-25 01:15 这一轮

- 验收站 `http://127.0.0.1:8000`；`scripts/cross_check.mjs` 核到热帖 / 102#3 / Q-A /「数论」与夹具一致。
- App 搜索可读网站接口。`flutter test` widget 与小程序 `read_path`/`read_model` 通过。
- 微信开发者工具 winget 安装因 UAC/取消失败（`0x800704c7`），仍无 AppID。目标未完成。

## 2026-11-25 L12：W33 窄屏、桌面与键盘补验

- Chrome DevTools MCP 在本机合成数据站点逐一检查 360、768、1440 CSS px 的首页新闻/热帖和讨论 102 第 3 楼。各页面 `document.documentElement.scrollWidth` 等于视口宽；首页新闻顺序和热帖排序一致。首页宽屏左右分栏，768/360 下新闻在前、热帖在后。
- 三个视口的讨论长矩阵公式均只在 `.formula-scroll` 内横滚：公式内容 `scrollWidth=1735`；容器 `clientWidth` 分别为 308、703、857 px，页面本身无横向溢出。正文和代码不放进公式滚动区。
- 键盘路径：首页 Tab 聚焦「跳到内容」（有可见焦点框），Enter 跳到 `#content`；再 Tab/Enter 打开新闻；文章按 Tab 到「进入讨论第 3 楼」，Enter 到 `/discussions/102#post-3`。问题 Q-A → `source-01` →「返回讨论第 3 楼」后，`#post-3` 位于视口顶部。控制台无消息。
- 页面模板当前没有 `<dialog>` 或 `<script>`，因此模态框关闭后的焦点归位没有现存交互可验；浏览器表单错误仍由网站集成测试覆盖。本轮为 DevTools 人工浏览器验收，未建立自动化 viewport E2E。
- 1440 首页时间戳曾被 7.2rem 网格列拆行。`home.html` 改用语义 `<time datetime=完整时间>` 并只显示日期；`test_w02_health_and_home` 的回归断言先失败后通过。最终 `uv run --locked pytest -q`：30 passed，1 条既有 Starlette/httpx 弃用警告。
- 截图归档在 `docs/worklog/l12-w33/`：`home-360/768/1440.png` 与 `discussion-360/768/1440.png`。这些截图使用合成新闻、讨论和问题数据。

