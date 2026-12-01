# L17 Windows 工作记录：小程序路由闭合与公开分享

日期：2026-11-26。车道：L17。数据：只使用本机合成网站和演示夹具。

## 发现与实现

- 新增页面路由闭合测试后，先在旧代码上复现失败：多处跳转把 `app.json` 已注册的页面错误地写成 `/index` 后缀，例如 `pages/discussion/detail/index`、`pages/news/submit/index`。修正专题、新闻、问题、搜索、来源和投稿页面的站内路径；共享夹具也使用同一规范路径。
- 在新闻详情、讨论楼层和开放问题页加入微信 `onShareAppMessage`。分享只接受公开对象与安全稳定 ID；不暴露草稿、申诉、风评、会话令牌或任意用户输入路径。没有可见楼层时采用通用标题，避免旧内容出现在转发预览。
- 修复冷启动分享没有页面栈时的回退路径，提供“去新闻首页”入口；楼层、问题和新闻仍按稳定 ID 重新读取。
- 新增路由闭合与分享行为回归，并同步 `community-mobile/miniprogram/fixtures/demo.json`、`community-mobile/contracts/v1/demo.json`、`community-mobile/app/assets/demo.json`。

修改范围：

- `community-mobile/miniprogram/pages/`：专题、新闻、投稿、讨论、问题、搜索、来源和我的页面路由；公开详情页分享/冷启动回退。
- `community-mobile/miniprogram/utils/client.js`、`utils/logic.js`：公开分享目标验证及规范路由。
- `community-mobile/miniprogram/test/`：`project_structure.test.js` 新增全工程路由闭合检查；更新相关既有期望；新增 `share_routes.test.js`。
- 三份跨端合成夹具：`miniprogram/fixtures/demo.json`、`contracts/v1/demo.json`、`app/assets/demo.json`。

## 验收

- Windows 11，项目入口 `. .\enter-community-env.ps1`，Node 22.23.2。`community-mobile/miniprogram` 中设置 `COMMUNITY_LIVE=1`、`COMMUNITY_ORIGIN=http://127.0.0.1:8000` 后执行 `node --test`：25 passed、0 failed、0 skipped。
- `. .\enter-community-env.ps1; node .\community-mobile\scripts\cross_check.mjs`：`ok: true`。网站与跨端夹具的热帖排序、102#3、Q-A 的 `pending_verification` 状态、`source-01` 关联和搜索首项一致。
- 联合验收 `node .\community-mobile\scripts\joint_acceptance.mjs`：`ok: true`。网站 Cookie、小程序和 Flutter 均解析为 `user-a`；热帖 10 条、102#3、Q-A `pending_verification`、`source-01` 一致；小程序主题 117 可由 Flutter 读回，Flutter 主题 118 可由小程序与网站读回，三端指向同一临时 SQLite。脚本结束后原演示站 `/health/live` 仍返回 `live`。
- 路由静态审计没有残留 `detail/index` 或 `submit/index` 页面目标。新闻、问题、楼层分享路径由纯逻辑测试验证；实际微信分享卡片及双设备冷启动仍需微信客户端验收。
- 网站 `uv run --locked pytest -q`：30 passed，1 条既有 Starlette/httpx 弃用警告。
- Flutter `flutter test --concurrency=1`：12 passed，1 个必须由 L15 同库联合脚本启动的用例按设计跳过；`flutter analyze`：No issues found。
- Android 在 `community-mobile/app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`，`BUILD SUCCESSFUL`。该 define 解码为 `COMMUNITY_ORIGIN=http://10.0.2.2:8000`。APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，182,582,994 字节，SHA-256 `3B60954A2A3471BF34D5B91B14737ABEAD8A5E05BA5EE642C82CD0792C41FE3D`。
- Android 35 AVD `app01-poc` 安装并启动该 APK；UIAutomator 读到“已与网站首页对齐”、合成新闻“学院简讯：数论讨论进入第三楼”、十大热帖和新闻/社区/开放问题/我的四个入口。AVD 已发出退出命令。没有实体 Android 手机。
- 微信开发者工具 Nightly v2.01.2601082 已登录（CLI `islogin` 返回 `true`），CLI 成功打开 `community-mobile/miniprogram/`。当前工程仍用 `touristappid`。IDE 弹出“信任此项目并运行”安全提示，阻挡模拟器实际运行；尚未得到 GUI 编译通过证据。本轮未预览、上传体验版或改账号信息。CLI 自动启动的 IDE 服务仅监听 `127.0.0.1:35542`。
- 与现有 `community-mobile/miniprogram/README.md` 的 Service Port 说明有差异：README 写 CLI 操作前需手动开启；本轮 v2.01.2601082 的 `cli open` / `islogin` 实测在 IDE 端口关闭时自动启动仅监听 `127.0.0.1` 的服务。该 README 位于仍标记进行中的 L13 写入范围内，本轮未改；建议由 L13 收口时核对更新。
- 微信分享回调依据官方小程序 API 类型定义：<https://github.com/wechat-miniprogram/api-typings/blob/master/types/wx/lib.wx.page.d.ts>。定义要求分享返回的 path 以 `/` 开始；本地测试检查本项目注册路径。

## 下一步与限制

- 在已打开的微信开发者工具安全提示中点“信任并运行”，确认工程能进入模拟器并无编译错误；再走新闻 → 102#3 → Q-A → source-01 → 原楼。若注册信息已提交且取得正式 AppID，可另行验证正式配置；本机当前工程仍用游客 AppID。
- 真实微信转发、两设备冷启动、审核/域名和体验版需要微信账号配置与设备；本回执只证明 Node 逻辑和合成 API 行为。
- 原工作目录与 `community-local-baseline` 不自动同步。本轮 L17 文件已另行审查并同步本地快照；仅本地 Git 提交，不推送；服务器检出和正式研究库未修改。