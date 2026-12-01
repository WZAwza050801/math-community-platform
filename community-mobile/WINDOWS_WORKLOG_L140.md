# L140：微信搜索入口及返回检查（2026-11-27）

## 范围与实现

- 仅使用 Windows 上的数学社区原工程、微信开发者工具 Nightly 2.01.2601082 的 `touristappid` 和 8999 本机合成演示。没有发布或连接正式服务器，未操作其他项目、真实账号或草稿。
- 发现搜索页此前虽已实现，却没有可供普通用户点击的入口。新增 `miniprogram/templates/search-entry.wxml`，在新闻、社区、问题目录分别提供搜索入口；默认范围分别为全部、讨论、问题，搜索页仍可切换。修改 `app.wxss`、三个目录的 WXML、`pages/search/index.js` 和相应测试。
- 新增 `scripts/wechat-return-check.mjs` 和测试：只在显式指定检查、本项目的游客开发版、指定本机演示、无社区账号或草稿、已进入数论专题的讨论且工具窗口可见时点击返回，并核对同来源、排序、原可见讨论和显示位置；不会打开或聚焦开发者工具。编译日志需另行检查。

## 实际验证

- 进入项目根目录，执行 `. .\enter-community-env.ps1` 使用 C 盘 Node 22；在 `miniprogram` 执行 `node --test test/*.test.js`：350 passed、1 项需单独启用的测试跳过。`scripts/wechat-local-check.ps1`：页面 WXML 17、WXSS 2、JS 30，错误 0。新模板也经实际开发者工具编译使用。
- `node --test community-mobile/scripts/wechat-return-check.test.mjs community-mobile/scripts/wechat-compile-check.test.mjs`：8 passed。联合验收 `node community-mobile/scripts/joint_acceptance.mjs`：隔离数据库 `ok: true`，网站、小程序和 Flutter 对同一账号、问题、楼层、发表、附件和证据撤回等一致；问题仍为待核验。
- 窗口可见时，在开发者工具游客模拟器实测新闻、社区、问题目录的新入口及相应搜索范围；搜索“数论”并打开讨论后用工具标题栏返回，搜索词和已核验结果仍在。数论专题打开讨论 104 后实际点击返回，回到原首个可见讨论 101；`wechat-return-check.mjs --check --demo-port 8999` 的实际返回检查也得到 `ok: true`。随后为检查脚本增加返回来源、夹具和排序保护，新增约束通过单元测试；该约束增强未重复称作 GUI 新回执。
- 排查发现本次工具窗口在后台时 `document.visibilityState` 为 `hidden`，1.5 秒内未观察到动画帧，讨论标题栏返回按钮隐藏；切到前台可见后动画完成、按钮出现，同一运行进程中实际返回成功。这是本机本次观察，不足以证明所有导航超时均有同一原因。尝试恢复先前前台窗口未成功，已告知用户。
- `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999`：实际触发编译、运行进程替换并读取两条新闻；日志仍观察到 4 条 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，检查以非零状态退出，不能称日志无错误。网络原因未确认。
- 本轮只读状态显示 WaterTian MCP 0.9.22 可用，微信 CLI 和 Service Port 可用，当前未检测到可用的官方内置 MCP；`jiawei686/wechat-dev-mcp` 先前未安装或配置，小游戏能力未验。本项目是小程序。WaterTian automator 完整无人值守闭环未验证成功，以上 GUI/CDP 检查不等于该闭环已完成。

## 限制与交接

- 微信开发工具跨页返回 GUI、正式 AppID、微信真机和微信登录仍待验；本机公开演示的 8999 数据不足一整页，跨页逻辑由隔离测试覆盖。Android 实体机、Mac/iOS、真实论坛和邮件、正式服务及凭据仍各待条件。前后台切换或重启后的列表位置尚不承诺恢复。
- Flutter 本轮未改，沿用 L139 的 242 passed、两项联验另跑、analyze、Android debug 构建及虚拟设备走查。包为 `app/build/app/outputs/flutter-apk/app-demo-8999-l139-debug.apk`，SHA-256 `EF62ACD5A5F4D3EABB04CBD021AB1AA72D6DA1E65B7EDBA1965CCCA2A6F0F1C1`。
- 原工作目录 `community-mobile/` 和独立 `community-local-baseline/` 不会自动同步；本轮相关文件应人工核对后同步快照。服务器检出与两者独立，未更新。
