# L20 Windows 工作记录：微信小程序 WXML 编译修复

日期：2026-11-26。车道：L20。环境：Windows 11、Node 22.23.2、微信开发者工具附带的 WXML 编译器。使用本机合成网站与夹具；未上传或发布。

## 问题与根因

- 用户提供的微信开发者工具截图显示 `pages/community/index.wxml:5`：`wx:else` 报 `wx:if not found`。
- 用本机开发者工具的 `wcc.exe` 单独编译该文件复现相同错误，退出码为 2。
- 将 16 个 WXML 页面逐个编译后，发现问题不止专题页：新闻热帖、开放问题列表、搜索结果也把 `wx:else` 和 `wx:for` 写在同一节点上，均触发该解析错误。
- 已把专题、热帖、开放问题和搜索列表都改为按 `state === 'ok'` / `topicsState === 'ok'` 显式显示；专题页的错误、空和成功状态各自使用独立的 `wx:if`。其余合法的独立 `wx:else` 条件链保持不变。

## 修改文件

- `community-mobile/miniprogram/pages/community/index.wxml`
- `community-mobile/miniprogram/pages/news/index.wxml`
- `community-mobile/miniprogram/pages/problems/index.wxml`
- `community-mobile/miniprogram/pages/search/index.wxml`
- `community-mobile/miniprogram/test/project_structure.test.js`
- `community-mobile/WINDOWS_WORKLOG_L20.md`
- 根目录 `SESSION_LANES.md` 的 L20 行。

新增结构回归，禁止任一 WXML 元素同时带 `wx:else` 和 `wx:for`，并检查专题页三个显式状态分支。

## 验收

- 回归先红：`node --test --test-name-pattern="WXML does not combine wx:else with wx:for" test\project_structure.test.js` 报出新闻、开放问题、搜索三个遗留节点；专题页的状态分支用例也在修复前失败。
- 用当前微信开发者工具安装目录下的 `node_modules\wcc-exec\wcc.exe` 对每个 WXML 文件分别执行 `wcc.exe -d -o NUL <file>`：修复前 16 个中 4 个失败；修复后 **16 个全部通过**。编译器输出版本为 core `v0.5vv_20211229_syb_scopedata`、CLI `20230804`。
- 先前一次完整 Node 测试因本地演示站未运行，实站一致性用例 `fetch failed`；按 README 用 `SITE_ENV=dev`、`DEMO_FIXTURES=1`、`COMMUNITY_DB=var/community.sqlite` 启动本机合成服务后重跑：`node --test` **27 passed**，`node ..\scripts\cross_check.mjs` 返回 `ok: true`。网站 `/health/live` 正常。
- 开发者工具完整 GUI 工程编译与模拟器页面验收尚待用户在已打开的 IDE 中重新点“编译”确认；WXML 原生编译器已覆盖全部页面。L13 车道仍负责总验收页、README、Mac 交接和 IDE 操作回执，本轮没有修改这些文件。

## 同步

- `community-local-baseline` 是独立 Git 快照；审查后将四个 WXML 文件、结构回归和本工作记录按文件哈希同步并仅作本地提交，不推送。
- 未修改服务器检出、正式研究库或小程序正式账号信息。
