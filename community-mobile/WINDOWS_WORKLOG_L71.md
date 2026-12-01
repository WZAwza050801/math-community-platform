# L71 小程序新闻投稿结果恢复

日期：2026-11-27；Windows、Node 22、Python 3.12/uv；仅用隔离 SQLite 和合成账号、稿件。

## 修改

- `community-web/site_app/writes.py`、`tests/test_governance.py`：本人提交状态查询增加 `news` 类型，只返回投稿账号的稿件编号，不回传正文，禁止缓存；验证未找到、跨账号、匿名及重复投稿。
- `miniprogram/pages/news/submit.js`、`submit.wxml`：新闻投稿填写时保存本机草稿；提交前保存稳定请求标识，处理中和结果不明时锁定编辑，重复点击不重复发；重开后先查回执，不存在才按原内容重发。旧响应、换号或换服务不能覆盖或发送旧稿；登录失效保留待确认记录。服务器明确拒绝时允许修改，成功后修改可开启新投稿。
- `miniprogram/test/news_submission.test.js`、`test/participate.test.js`：覆盖响应丢失、并发点击、查不到后原样重试、无效回执、存储异常、登录失效及页面离开；在独立服务模拟服务端写入成功而客户端丢失响应，重开后仅查回执，不再发第二次投稿。接口说明见 `contracts/README.md`。

## 验收

- 工作区根目录加载 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：**99 passed**；有既有 Starlette/httpx 弃用警告。
- 小程序 `node --test test/*.test.js`：**138 passed、1 skipped**；`community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、26 个 JavaScript 检查无错误。回归先在旧实现失败，再修改通过。
- 三端隔离联合验收 `node community-mobile/scripts/joint_acceptance.mjs` 返回 `ok: true`，两个 Flutter 联验单独通过，问题 Q-A 仍为待核验。该联合脚本覆盖既有阅读和讨论，新闻丢响应由上面的独立服务测试覆盖。
- Flutter 源码未改；Flutter 65 passed/2 skipped、analyze 及 Android debug 构建沿用 L67。APK 未更新。

## 限制与交接

当前既有退出及换号逻辑会在用户主动退出或直接换号时清除当前账号草稿，因此未确认新闻投稿跨主动退出或直接换号的保留仍待完善；服务端回执本身仍存在，但客户端可能丢失本机请求标识。微信本地草稿未额外加密。旧版网站不支持新闻状态查询时会保留待确认状态并提示重试，不能自动确认；用户原有 8000 网站进程未重启。微信 GUI、真机和真实账号联调仍待验。代码及记录需同步独立本地快照，未推送或发布。
