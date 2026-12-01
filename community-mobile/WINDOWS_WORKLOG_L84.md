# L84 小程序通知可靠打开

日期：2026-11-27；Windows、Node 22.23.2；使用合成账号、隔离网站和临时 SQLite；未切换其他微信开发者工具工程。

## 修改

- `miniprogram/pages/me/index.{js,wxml}`：点击通知只使用当前列表中的编号和目标，确认服务器已读回执后才跳转；处理中阻止重复点击。网络或回执异常提示状态未确认，可重试；跳转失败明确提示。页面离开、账号或服务切换后忽略迟到响应；失效会话清除私人视图并保留可恢复草稿；早先的通知列表结果不能覆盖刚确认的已读状态。
- `miniprogram/test/notice_open.test.js`：10 项逻辑测试覆盖响应丢失重试、重复点击、无效回执、无目标、错误目标、跳转失败、离页和换号、失效会话与旧列表。
- `miniprogram/test/participate.test.js`：隔离站模拟服务器已标记通知但响应丢失，验证小程序不错误跳转、重试后按服务器通知目标进入；仅修改该测试临时 SQLite 的目标楼层以模拟撤下，再验证讨论页显示撤下且不包含该楼内容，随后恢复测试数据。`miniprogram/README.md` 更新行为说明。

## 实际验收

根目录 `. .\enter-community-env.ps1`：

- 小程序目录 `node --test`：194 passed、1 skipped；新增通知逻辑中断网后仍错误跳转的问题在修复前已复现。隔离站的模拟撤下只验证读取与权限重查，不代表完成正式论坛撤下管理。
- `community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、27 JavaScript 检查通过；这不是微信 IDE 的完整工程编译。
- `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离服务 `ok: true`；完整跨端读取和问题证据状态一致。通知的响应丢失与撤下专项由上述隔离站用例执行，不由通用联验推断。
- Flutter 源码未变；Flutter 全量测试与 Android debug 构建沿用 L83。

## 限制与交接

微信开发者工具完整编译、模拟器交互、真实微信身份及真机弱网和通知行为仍待验。断网提示表示服务器结果暂未确认；重试依赖当前网站已读接口的重复调用能力，不能推断真实论坛适配器也有同样行为。本机独立 Git 快照按车道逐项同步核验，提交记录见根目录 `SESSION_LANES.md`；原目录和服务器不自动同步，未推送或发布。
