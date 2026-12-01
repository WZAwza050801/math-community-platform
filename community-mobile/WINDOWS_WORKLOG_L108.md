# L108 微信开发者工具运行检查与夹具加载修复

日期：2026-11-27；Windows，微信开发者工具 Nightly 2.01.2601082，运行基础库 3.18.1，游客 AppID，Node 22，Python 3.12/uv.lock。仅使用本机临时 SQLite 与合成数据，没有上传或发布。

## 发现与修复

- WaterTian wechat-devtools-mcp 0.9.22 已配置，可在本会话调用 IDE、编译包装器及 CDP 日志；jiawei686/wechat-dev-mcp 未安装或配置，其小游戏能力在本机未验证。工具内置 CLI 可用；未发现独立内置 MCP。
- 实际打开项目并信任运行后，MCP 的 compile 返回 compiled=true，但同时报告 `× Preview`、空 compile_info、自动化重连失败，不能单独作为成功证据。IDE 手动编译后 CDP 报 `module fixtures/demo.json.js is not defined`，首页空白；Node 测试此前支持直接 require JSON，不能证明微信运行时支持。
- `utils/logic.js` 改用 `fixtures/demo.js`；JS 由原 `demo.json` 生成；`test/fixture_runtime.test.js` 在禁止 JSON 模块加载条件下检查载入和数据相等，防止数据漂移。修改包括以上三个文件及本记录、README。

## 实际验收

- 本机隔离站 `SITE_ENV=test`、`DEMO_FIXTURES=1`、临时数据库 `math-community-l108-wechat.sqlite`、127.0.0.1:8000；API home 返回 200。
- IDE 中重新点击编译后，模拟器实际展示学院新闻和十大热帖，点击社区显示专题列表，点击开放问题打开 Q-A 档案，画面显示原题待核验、特例证据及撤回；不是正式数据。原 JSON 模块错误消失。CDP 8 秒采集另有微信 `SdkReport` 请求连接关闭和 4 项环境警告；不能宣称所有控制台错误清零。
- `node --test test/fixture_runtime.test.js`：修复前失败，修复后通过；`node --test`：249 passed、1 skipped。根目录加载 `. .\enter-community-env.ps1` 后运行 `.\community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。首次误输根目录 `scripts` 路径失败，随后使用正确路径通过。
- automator start 尝试后 TCP 端口可监听但 websocket/currentPage 未应答，`verified=false`；自动截图、自动点击、自动回归闭环仍未接通。IDE 手动编译和系统窗口点击配合 CDP 日志定位、修复、复编构成这次实际检查，不能称为全自动闭环。微信真机、体验版、正式 AppID、正式合法域名和小游戏仍待各自验证。

## 交接

微信工具中打开 math-community 工程；右侧模拟器可点新闻、社区、开放问题和我的。站点未运行时双击 `community-web/start-demo.cmd`，保持窗口打开，再在 IDE 点击编译。端口 8000 若被占用，先核对现有服务，不覆盖。原工作目录和 `community-local-baseline` 是独立副本，本轮代码、测试、README 和记录需要单独同步；服务器不自动同步。
