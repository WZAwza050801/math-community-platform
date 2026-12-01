# L122 微信运行日志与开发环境接口

2026-11-27，Windows，Node 22.23.2，微信开发者工具 Nightly 2.01.2601082，游客项目，运行基础库 3.18.1。本轮只操作现有数学社区开发工具窗口及本机合成演示站，不上传、发布或修改真实数据。

## 发现与修改

- 已打开的工程、当前页面和缓存经 CDP 只读检查：新闻页，连接 `http://127.0.0.1:8998`，`community.*` 缓存仅 `community.devPort`，没有社区会话或草稿。现有 8000 和 8998 进程未重启。
- WaterTian `wechat_inspector(action=cdp, cdp_port=19222)` 在编译前捕获 `wx.getSystemInfoSync is deprecated`。项目的 `utils/dev_environment.js` 确实使用该接口检测本机开发工具；该提示也可能由工具或其他代码触发，不能仅凭日志证明其唯一来源。
- `utils/dev_environment.js` 优先使用当前工具中实测存在且返回 `platform: devtools` 的 `wx.getDeviceInfo()`；旧基础库没有新接口时保留 `wx.getSystemInfoSync()` 回退。两种路径仍必须同时满足开发工具和 `envVersion=develop`，接口异常或缺失时不开放切换入口。未更改端口存储和会话处理规则。
- `test/dev_environment.test.js` 新增新接口优先、异常时关闭、真机和正式版关闭及旧接口兼容测试。首次专项测试在修改实现前按预期失败，修复后 9 项通过。官方页面在本环境尝试访问未成功；可用性由实际开发工具及项目测试核对，旧基础库实机仍待验。

## 验收

- 在已打开的目标项目上，通过 CDP 检查项目路径、新闻页、8998 地址及仅含演示端口的缓存；随后定位 IDE 的 `title=编译` 按钮，以 CDP 输入事件实际点击。第一次临时诊断脚本的一次命令超时，不能判断该次动作是否执行；复查页面状态后，使用持久连接发出按下与释放并收到两个回执，没有重复发送未确认的写操作。此方法仍是本次临时操作，尚未形成通用可复跑自动化工具。
- 重新编译后 `wechat_inspector(action=cdp, duration=5, detail_level=concise)` 捕获 1 条 `SdkReport` 网络连接关闭错误和 3 条工具警告；未再次看到上述设备信息弃用警告。统计请求属于微信工具网络请求，不能声称控制台完全无错误，也不能认定其与项目接口错误相同。
- CDP 在真实小程序运行环境从新闻切到“我的”，读到 `devToolsVisible=true`、`devPort=8998`；再切回新闻页，最终新闻 2 条、仍连接 8998、缓存仅演示端口。此操作是程序化页面切换及读取，并非人工点击或真机验收。
- 小程序目录 `. ..\..\enter-community-env.ps1` 后 `node --test test/*.test.js`：295 passed、1 skipped；根目录 `. .\enter-community-env.ps1` 后 `community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，Flutter 两项联合测试通过，临时数据核对同一账号、Q-A、讨论楼层、来源及证据，示例问题仍为待核验。
- 本轮未改网站和 Flutter；完整网站 202、Flutter 197 项和 Android debug 构建沿用 L121。WaterTian automator 自动连接仍未验证成功，本轮没有再运行可能重新打开项目的 `auto` 或 `open`；真实 AppID、微信及 Android 真机、Mac/iOS、正式论坛和服务分别待验。

## 交接与版本

修改原工作目录 `community-mobile/miniprogram/utils/dev_environment.js`、`test/dev_environment.test.js`、小程序 README 与本记录，需同步独立 `community-local-baseline`；根目录车道和进度表不在该快照。原目录、快照、服务器检出不自动同步，本轮未推送或部署。
