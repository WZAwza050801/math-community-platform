# L72 小程序退出和换号后的草稿恢复

日期：2026-11-27；Windows、Node 22、Python 3.12/uv；只用隔离 SQLite 和合成账号、稿件。

## 修改

- `miniprogram/utils/client.js`：直接切换账号时将原账号的非空草稿及待确认请求按原账号、原服务暂存在本机，再登录原账号和服务时恢复；不将原令牌保存在暂存记录。空草稿不形成无意义的恢复项。未指定服务时不允许替换已有服务绑定的会话。
- `pages/me/index.js`：服务器确认本机退出后保留未发表草稿并提示用户；用户可继续通过已有确认入口清除待恢复草稿。服务器已退出但本机存储失败时保留原记录并说明状态。账号注销成功仍清除当前账号活动草稿，其他账号的暂存草稿不受影响。
- `test/client_state.test.js`、`test/me_session.test.js`、`test/participate.test.js`：测试直接换号、确认退出、无服务来源、存储失败及注销隔离；在独立服务实测新闻投稿响应丢失后退出、原账号登录、切换另一账号再切回，原请求标识保持不变且只查询回执，不重复投稿。
- `contracts/README.md` 更新退出与新闻投稿恢复规则。

## 验收

- 根目录 PowerShell 加载 `. .\enter-community-env.ps1`；小程序 `node --test test/*.test.js`：**144 passed、1 skipped**；新增针对性回归在修改前失败、修改后通过，并核对退出请求期间更新的最新草稿。
- `community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、26 个 JavaScript 检查无错误；`node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验通过，Q-A 仍为待核验。
- 网站和 Flutter 源码未改；网站 99 passed、Flutter 65 passed/2 skipped、analyze 和 Android debug 构建沿用 L71/L67，未更换 APK。

## 限制与交接

草稿保存在微信本地存储，未额外加密；清缓存、卸载或用户确认删除后不可恢复。直接换号不代表旧服务端会话已远程撤销；主动退出才发送撤销请求。单独保存的待确认举报记录不在本轮草稿机制内。旧服务若不支持新闻回执查询仍需升级。微信 GUI、真实微信账号、真机及 Mac/iOS 待验；未重启用户当前的其他微信工程和 8000 端口演示进程。

本轮文件需逐项同步到独立的 `community-local-baseline` 并本地提交，不会自动同步原目录或服务器检出；未推送或发布。
