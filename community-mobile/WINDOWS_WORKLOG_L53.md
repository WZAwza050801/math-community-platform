# L53 微信开发者工具 MCP 安装与接入检查

日期：2026-11-26。Windows；本机数学社区原工程，合成演示数据。未上传、发布或连接正式研究库。

## 本轮操作

- 先检查既有 L26 记录、`cli.bat --help`、运行进程和本会话工具列表。机器安装微信开发者工具 Nightly 2.01.2601082，有官方 CLI；未看到独立 `compile` 子命令。本会话未暴露任何微信 MCP。用户当前打开的窗口是 `pz-wx-catalog-de43`，保留其窗口与状态。
- 本机服务端口 `127.0.0.1:35542` 在监听，所选 MCP 的 `wechat_ide(status)` 报 `service_port_enabled: true`。官方内置 MCP 心跳 `/mcp/heartbeat` 返回 HTTP 404；该版本、当前端口未检测到可用内置 MCP，不能推广为所有微信开发者工具均无此功能。
- 安装 WaterTian `wechat-devtools-mcp==0.9.22` 到用户级 uv 独立工具环境，使用 `codex mcp add wechat-community-local` 配置微信 CLI、数学社区原工程路径和 Node 22 绝对路径；原 Codex 配置备份为 `C:/Users/31168/.codex/config.before-wechat-mcp-20261126.bak`。没有写入 AppSecret 或平台凭据。`codex mcp get wechat-community-local` 显示已启用。当前会话是否能动态发现新增工具取决于客户端加载时机；重新载入后仍需实测。
- 从上游固定提交 `c1ead83b8c2c54548bb2fbd56e11dc247a2e5162` 保留其配套说明和工具参考至 `C:/DevToolchain/WeChatDevToolsMCP/reference-0.9.22/`，作为本机参考；没有注册为跨会话可自动发现的 skill。上游文档说明此工具的 `open` 默认动作可能重启 IDE，所以此处只做只读检查。
- `jiawei686/wechat-dev-mcp` 没有安装或配置。上游仓库说明支持小程序和小游戏，但本机 npm 查询的发布版本是 1.0.1，而仓库当前源代码标为 2.0.0；未用小游戏项目验证 Windows 兼容性。本数学社区是 `compileType: miniprogram`，先使用 Windows 文档较完整的 WaterTian 工具；小游戏能力以后需单独按实际项目和固定版本验收。

## 实测结果

- 使用安装环境的 Python MCP 客户端直接启动该服务、完成 MCP initialize、列出 7 个工具；`wechat_ide(status)` 成功识别 CLI、项目目录、Node 和游客 AppID。`wechat_file(list_pages)` 读到 16 个项目页面。该工具把没有独立 `.wxss` 的页面标成不完整，本项目使用全局 `app.wxss`，此标记本身不说明页面有缺陷。
- 根目录 `. .\enter-community-env.ps1` 后运行 `.\community-mobile\scripts\wechat-local-check.ps1`：16 个 WXML、22 个 JavaScript，错误 0。小程序目录运行 `node --test`：89 passed、1 skipped；随后以项目入口设置 Node 环境重跑点状报告，退出码 0。
- 原有合成数据网站 `http://127.0.0.1:8000/health/live` 返回 `live`，首页接口返回两条合成新闻和十条热帖。该服务为此前运行的进程，未重启以免打断用户，新版 Python 服务端功能要重启后才会加载。
- 前次用户截图中的专题 `wx:else` 报错已在 L20 修复：该页面现在按成功状态显示，WXML 编译器检查通过。尚未在本次 GUI 中验证修复后的完整工程编译与显示。

## 限制与下一步

- 配置与 MCP 握手成功不等于完整编译、运行时日志、截图和页面交互闭环已完成。微信开发者工具当前打开其他项目；在用户方便时进入 `math-community` 项目，再按用户选择的时机验证编译、错误收集、修复和重新编译，注意避免工具默认 `open` 关闭其他项目。游客模式、真实 AppID、微信真机和体验版分别验收。
- 项目代码未改变；修改小程序 README、本记录、车道表及进度总表。README 与本日志需同步独立 `community-local-baseline`；用户级工具、Codex 配置和临时文件不属于项目 Git 快照。原工程、独立快照与服务器检出不会自动同步。
