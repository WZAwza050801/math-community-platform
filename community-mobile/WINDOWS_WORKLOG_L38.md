# L38 举报结果恢复

日期：2026-11-26。Windows；Node 22.23.2、Python 3.12 / uv、微信开发者工具自带 WXML 编译器。使用隔离 SQLite 和合成账号、数据。

## 实现

- 后端扩展 `GET /api/v1/me/submissions/report/{intentId}`：仅用当前登录身份查询本人提交，未找到返回 `found: false`，找到时仅返回受理编号，不返回举报说明、对象或审核状态；私有响应禁止缓存。这个回执不代表举报成立。
- 小程序在发送举报前保存同一份请求到本机，并以服务地址、账号和楼层区分；无法保存时不发送。重开页面后先查回执，未查到才按原内容和原标识重试；查询失败时保留待确认状态。等待时锁定原内容，防止重复点击及账号切换后旧结果覆盖新账号界面。已受理后删除本机记录。页面提示暂存行为；待确认记录跨退出登录保留于设备本机，仅原账号同一服务的同一楼层可在页面恢复。设备清除存储、卸载或更换设备后不能恢复此本地记录；本机记录包含举报说明。
- 修改 `community-web/site_app/writes.py`、`community-web/tests/test_governance.py`、`community-mobile/miniprogram/pages/report/index.js`、`index.wxml`、`community-mobile/miniprogram/test/report_recovery.test.js`、`participate.test.js`、`community-mobile/contracts/README.md`、本记录与根目录 L38 车道。

## 验收

- 根目录加载 `. .\enter-community-env.ps1`；网站目录 `uv run --locked pytest -q`：**37 passed**，有现有 Starlette/httpx 弃用提示。新增接口测试覆盖本人回执、其他账号不可见、匿名拒绝、无缓存及不返回说明。
- 小程序目录 `node --test`：47 项、**46 passed / 1 skipped**；新测试覆盖网络失败后重开、先查再用原内容重试、存储失败不发送、重复点击、切换账号、延迟响应以及旧回执不能删除新的待确认记录。实站测试启动独立合成网站，让首个举报实际被后端受理后人为丢弃响应；重开页面查询到同一受理编号且只发送过一次 POST。
- 根目录 `.\community-mobile\scripts\wechat-local-check.ps1`：16 个 WXML 与 21 个 JavaScript 检查无错误。这不是微信开发者工具 GUI 完整编译，也不是微信真机验收。
- 若较早请求结果未知、恢复重试又被永久拒绝，小程序目前会保留锁定状态等待进一步处理，尚无用户主动放弃的界面。Flutter 举报弹窗关闭后或进程终止后的恢复尚未接入；实体设备、微信登录及 IDE 完整编译依旧待验。新查询接口已可供后续 Flutter 接入。

## 同步

本轮精确文件同步到独立 `community-local-baseline` 后逐项校验哈希并本地提交，提交号见根目录 L38 车道；车道表位于快照之外。未推送、未改服务器检出或正式研究库。
