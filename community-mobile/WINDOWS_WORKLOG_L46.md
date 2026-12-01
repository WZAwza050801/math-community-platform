# L46 小程序讨论、问题与原楼

日期：2026-11-26。Windows，Node 22.23.2、Python 3.12 / uv；测试只使用临时合成 SQLite。原演示服务留给用户预览，测试使用独立端口和数据库。

## 修改

- 小程序讨论页列出当前公开讨论关联的问题，点击后把实际阅读的主题和楼层传给问题页；无效问题、缺失或撤下的目标不能通过该入口打开。
- 问题页只有在服务端仍返回该问题与主题的公开关联、且楼层参数有效时才保留来路。没有有效来路时展示相关讨论入口，不称为“返回”；从事件打开来源也保留真实来路。
- 返回原楼优先回到页面栈中已有的讨论页，其前台恢复逻辑会重新向网站核查；若没有该页面，则通过正常讨论入口重新读取。来源页识别讨论页实际加载的楼层编号，避免漏掉已有页面。
- 修改 `community-mobile/miniprogram/utils/read_model.js`、`pages/discussion/detail.js`、`pages/discussion/detail.wxml`、`pages/problems/detail.js`、`pages/problems/detail.wxml`、`pages/source/index.js`、`test/source_page.test.js`、`test/read_model.test.js`，新增 `test/discussion_problem_navigation.test.js` 和本记录。根车道和进度总表已更新。

## 验收

- 根目录 `. .\enter-community-env.ps1`，小程序目录执行 `node --test`：**83 passed、1 skipped**；联验专用用例在常规运行中按设计跳过。新增回归先在旧代码失败，修复后通过，覆盖不同关联问题、实际第 4 楼、事件来源、无效或不相关来路、已撤下楼层和返回已有页面栈。
- 同一测试套件使用独立临时网站及真实本地 API，逐页模拟：讨论 102#4 → Q-A → 事件 E2 的 source-02 → 返回 102#4；返回后重新读取讨论，Q-A 仍 `pending_verification`。该验证是页面逻辑与本地 API 联合测试，不是微信模拟器 UI 操作。另一项测试在返回前撤下原楼，验证重新读取后不恢复旧内容。
- 根目录 `community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML 与 22 个 JavaScript 检查通过。`node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同一 user-a、102#3 和 Q-A，双端写入后原题仍待核验。
- 本轮未修改网站与 Flutter，沿用 L45 网站 40 passed、Flutter 44 passed / 1 skipped、Android debug 构建成功的回执；未重复运行。小程序完整 IDE 工程编译、实际页面滚动/点击和真机仍待验。

## 同步与后续

上述文件逐项同步至独立本地 Git 快照，提交号见 L46 车道；原工作目录和本地快照不会自动同步，未推送，也未修改服务器检出或正式研究库。用户使用的 `127.0.0.1:8000` 演示服务没有重启，进入微信开发工具的数学社区项目后需重新编译才能看到小程序更新。
