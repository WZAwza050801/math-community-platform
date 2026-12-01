# L69 小程序退出与失效会话

日期：2026-11-27；Windows、Node 22、Python 3.12/uv；仅使用隔离 SQLite 和合成账号，不连接正式平台。

## 修改

- `miniprogram/pages/me/index.js`：退出仅在服务确认成功时显示成功并清除当前账号会话；失败或响应不明保留重试。本人接口返回 401 时清除令牌和屏幕上的过期资料；其他错误不当成退出。旧响应不得清除新账号或不同服务的会话。
- `miniprogram/utils/client.js`、`pages/auth/index.js`：会话失效时将未发表草稿按服务地址和账号暂存在微信本地，不保存旧令牌；同账号同服务登录后恢复，其他账号不可读。登录响应过期、页面离开、切换账号或服务后不覆盖当前会话；无效登录响应不跳转。
- `pages/me/index.wxml`：有待恢复草稿时提供确认后清除的入口；清除对话期间换号或草稿变化不能删除新状态。明确保留可恢复草稿，避免把普通会话过期误判为账号注销。
- `test/auth_session.test.js`、`test/me_session.test.js`、`test/client_state.test.js` 和 `test/participate.test.js`：覆盖慢响应、弱网、未确认退出、登录覆盖、跨服务/账号草稿隔离、主动清除和真实隔离服务退出后响应丢失；`contracts/README.md` 记录行为与限制。

## 验收

- 工作区 PowerShell 加载 `. .\enter-community-env.ps1`；小程序 `node --test test/*.test.js`：**119 passed、1 skipped**。新增回归在修改前先失败后通过；失效响应到达时读取最新草稿，避免覆盖刚刚的修改。
- 隔离站点实测先成功撤销登录并丢弃响应，小程序仍保留会话供重试，原令牌访问本人接口返回 401；重复退出成功后清理；单独使会话失效后，同账号重新登录可恢复草稿。
- `community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、26 个 JavaScript 检查无错误。三端隔离联合验收 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验单独通过，Q-A 保持待核验。
- 网站源码与 Flutter 源码未改；网站 98 passed、Flutter 65 passed/2 skipped、analyze 与 Android debug 构建沿用 L67/L68 验证。未更换 APK。

## 限制与交接

待恢复草稿存在微信本地存储，未额外加密；清缓存、卸载或用户确认清除后不可恢复。当前真实微信登录/绑定未接入；微信 GUI、真机、跨设备即时退出、服务器权限策略仍待各自条件。草稿保护仅覆盖已有正文草稿，不声称清除独立保存的待确认举报记录。用户现有微信工程及 8000 端口服务未重启。

本轮代码和记录需同步独立 `community-local-baseline`，不会自动同步原工程或服务器；未推送、发布或修改正式研究库。
