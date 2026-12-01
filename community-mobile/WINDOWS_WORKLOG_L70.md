# L70 小程序跨服务会话与草稿隔离

日期：2026-11-27；Windows、Node 22、Python 3.12/uv，独立合成 SQLite 和测试账号。未访问正式平台。

## 修改

- `miniprogram/utils/client.js`、`utils/net.js`：新登录会话绑定服务地址；服务变化时不向新服务发送旧令牌，原服务草稿按服务与账号暂存。旧版没有服务地址的登录一律移除本机令牌，草稿标记为来源不明，不猜测归属。
- `pages/composer/index.js`、`pages/me/index.js`：编辑器与本人资料按账号和服务检查，切换服务后不显示或发送旧草稿、资料、申诉或注销凭据；旧请求响应不能覆盖新服务页面。注销入口只在登录时显示。
- `pages/me/index.wxml`：提供旧版草稿确认恢复入口，要求用户确认账号和服务；同类新草稿已有内容时不覆盖。可继续通过确认清除入口删除本机待恢复草稿。
- `test/server_isolation.test.js`、`test/participate.test.js`：覆盖同编号跨服务、旧版迁移、存储失败、页面及操作竞态、恢复冲突，并用两套独立合成站点实测；其他相关测试夹具显式声明其服务地址。`contracts/README.md` 记录迁移和远程撤销限制。

## 验收

- 根目录执行 `. .\enter-community-env.ps1` 后在小程序目录运行 `node --test test/*.test.js`：**128 passed、1 skipped**；新增跨服务测试先失败后通过。
- 两个本机隔离服务都含 `user-a`：从第一站切换第二站时，第二站的本人接口收到无令牌请求并返回 401；同编号登录第二站不带入第一站草稿，切回第一站并重新登录后可恢复。测试结束只关闭自己启动的服务并清理自己的临时库。
- `community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、26 个 JavaScript 检查无错误。三端独立联合验收 `node community-mobile/scripts/joint_acceptance.mjs` 返回 `ok: true`，两个 Flutter 联验通过，问题 Q-A 仍为待核验。
- 网站和 Flutter 源码未改；网站 98 passed、Flutter 65 passed/2 skipped、analyze 和 Android debug 构建沿用 L67/L68。APK 未更换。

## 限制与交接

升级后旧版小程序账号需重新登录；来源未记录的旧草稿须由用户确认原账号及原服务后才能恢复。暂存内容仍在微信本地、未额外加密；迁移不向旧服务器发送令牌或远程撤销旧会话。真实微信登录、GUI/真机、正式服务安全配置及待确认举报记录清理仍待验。没有重启用户其他微信工程或现有网站进程。

本轮文件需逐项同步独立 `community-local-baseline` 并本地提交；原工程、快照和服务器检出不会自动同步。未推送或发布。
