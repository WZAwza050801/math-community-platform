# L151：微信主题类型选择与服务兼容（2026-11-28）

## 修改

- 微信 `pages/composer/index.{js,wxml}` 增加普通讨论、证明尝试、新问题及暂不标注的选择；草稿保存类型，待确认时锁定输入，账号或服务变化时清除当前页旧内容。`utils/client.js` 只在有明确类型时添加 `topicKind`，旧待确认请求仍不多发字段。
- `community-web/site_app/main.py` 提供不缓存的 `/api/v1/capabilities`；`site_app/writes.py` 对带类型的新主题回执和本人提交查询返回已保存类型，旧的无类型回执形状保持兼容。小程序确认服务能力后才提交类型，且收到回执必须匹配；旧服务、网络错误、回执缺失或不一致时不视为成功并保留草稿。待确认稿先查原回执，必要时才检查服务能力并重试。
- `miniprogram/test/submission_recovery.test.js` 覆盖支持/旧服务、旧稿原样重试、类型回执缺失、待确认查询、查能力时切换账号等；网站类型测试覆盖能力标记和带类型回执。
- `scripts/joint_acceptance.mjs` 使用小程序共用请求体提交合成“证明尝试”，验证同账号网站和 Flutter API 可读该类型、回执保持一致，重试不重复；这不是 Flutter 类型选择界面验收。

## 测试与运行

- Windows、Node 22、Python 3.12、Flutter 3.50.1；根目录 `. .\enter-community-env.ps1`。网站 `uv run --locked pytest -q`：226 passed、1 条 Starlette 依赖弃用警告；小程序 `node --test test/*.test.js`：366 passed、1 项 opt-in skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离数据库 `ok: true`；小程序、网站和 Flutter API 对同一主题的 `proof_attempt` 一致，问题证据撤回后待核验。
- 微信开发者工具游客项目、8999：`node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999` 最终代码实际点击编译、运行进程更新并读到两条合成新闻；脚本非零退出，日志中有 8 条 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，可能重复或包含历史回放。未在模拟器点击类型页面或在该页面实际提交，不据此断言无其他运行问题。
- 8999 原网站仍是旧进程，不提供新能力接口；本轮未重启或修改其数据库。它不能用于提交有类型的主题，客户端会保留草稿并提示。实体微信、Android 真机、iOS 及真实平台服务仍待验；Flutter 类型选择和小程序类型展示尚未实现。

## 后续与同步

- 继续完成小程序列表/详情类型显示、Flutter 类型选择和草稿兼容，再以隔离服务验证三端界面、切换服务和撤下。旧待确认请求必须保持请求体，不能用默认类型覆盖。
- 原工程、独立本地 Git 快照和服务器检出不会自动同步。本轮相关源码、测试、交接需核对后同步本地快照；不推送或部署，快照号见根目录车道登记。
