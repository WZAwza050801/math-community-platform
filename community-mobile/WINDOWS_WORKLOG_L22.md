# L22 Windows 工作记录：小程序退回修订结果恢复

日期：2026-11-26。车道：L22。环境：Windows 11、Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1、微信开发者工具自带 WXML 编译器。仅使用本机合成账号与隔离 SQLite；未访问服务器检出或正式研究库。

## 实现

- 扩展 `GET /api/v1/me/submissions/{kind}/{intentId}`，增加 `kind=revision`，并按当前账号、`revise` 动作及稳定请求标识查询。
- 命中时从主题读取当前审核状态和版本；只返回主题/楼层编号、状态、版本、提交编号，不返回修订稿正文或请求摘要。未找到和其他账号仍为 `{"found": false}`，响应使用 `Cache-Control: private, no-store`。
- 小程序退回稿修订现在在提交结果未知时先查状态：命中则恢复当前主题结果；未命中才按原正文、原 `expectedVersion` 和原 `intentId` 重放。待确认期间将草稿字段锁定并持久化必要元数据；查询失败时保留草稿，不重复提交。
- 共用契约说明现包含修订状态查询。没有更改服务端审核规则、问题档案状态或 Flutter 业务代码。

## 修改文件

- `community-web/site_app/writes.py`
- `community-web/tests/test_governance.py`
- `community-mobile/contracts/README.md`
- `community-mobile/miniprogram/pages/composer/index.js`
- `community-mobile/miniprogram/test/submission_recovery.test.js`
- `community-mobile/WINDOWS_WORKLOG_L22.md`
- 根目录 `SESSION_LANES.md` 的 L22 行。

## 验收

- 回归先红：新增的网站 `w37` 与小程序“退回修订结果恢复”用例在实现前分别因接口返回 422、客户端直接重发而失败；实现后通过。
- 网站：在 `community-web` 执行 `uv run --locked pytest -q`，**33 passed**，有一条既有 Starlette/httpx 弃用警告。新增用例覆盖本人查询、跨账号隐藏、未命中、只返回最小字段、no-store，以及后续审核后返回最新状态。
- 小程序：在 `community-mobile/miniprogram` 执行 `node --test`，**33 passed、1 skipped**。跳过项为需通过 `COMMUNITY_LIVE=1` 显式启用的既有实站用例；新增用例覆盖命中后不重复提交、未命中后按原版本和请求标识重放，以及明确版本冲突后解锁并提示刷新。
- 微信 WXML：使用开发者工具安装目录中的 `wcc.exe -d -o NUL` 编译 `pages/` 下全部 **16/16** 模板通过。没有通过 GUI 点击重新执行整工程编译或预览。
- 跨端夹具：`node community-mobile/scripts/cross_check.mjs` 返回 `ok: true`；核对热帖顺序、102#3、Q-A `pending_verification`、source-01 与搜索结果。
- Flutter：`flutter test --concurrency=1` 为 **16 passed、1 skipped**；跳过的联合用例由联合脚本执行。`flutter analyze` 输出 `No issues found!`。本轮未改 Flutter 文件。
- 联合验收：`node community-mobile/scripts/joint_acceptance.mjs` 返回 `ok: true`。网站、小程序与 Flutter 均为 `user-a`，读写同一临时 SQLite；网站读回两端主题，102#3、Q-A、source-01 一致，Q-A 仍为 `pending_verification`。
- Android debug APK 与 AVD 没有因本轮只改网站/小程序而重建；L21 的 Android 构建与 AVD 安装启动结果仍适用于未修改的 Flutter 代码。实体 Android 手机、微信真机和正式 AppID 未验。

## 限制与后续

- 小程序完整 IDE 工程编译/模拟器路径尚未复验；本轮证明的是 16 个 WXML 模板通过微信工具的原生编译器，不能替代 IDE 的整工程走查。
- 本轮没有执行 DevTools 预览、上传体验版或正式发布。项目仍用 `touristappid`。
- Mac/iOS、实体设备、正式平台凭据、真实论坛/邮件与服务器部署仍分别待外部条件具备后验收。

## 同步

- `community-local-baseline` 是独立 Git 快照。本轮将上述 5 个代码/契约文件和本工作记录逐文件哈希核对后同步，仅在本地提交；未推送。
- 根目录 `SESSION_LANES.md` 不属于该快照；对应本地提交号记录在 L22 行。
- 未修改服务器 `math-research-platform/source`、正式研究库或远端仓库；`uv.lock` 和 `pubspec.lock` 未改。
