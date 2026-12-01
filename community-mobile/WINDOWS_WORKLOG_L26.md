# L26 微信开发者工具自动化接入检查

日期：2026-11-26。范围：Windows 原工程 `community-mobile/miniprogram`；仅本机合成数据，不上传、不发布。

## 检查结果

- 工具安装目录 `C:\Program Files (x86)\Tencent\微信web开发者工具`，内部 package.json 记录 Nightly `2.01.2601082`。本机自带 `cli.bat` 和 `wcc.exe`。当前 CLI 帮助列出 `open`、`auto` 等操作，没有独立的 `compile` 命令；未发现可用的内置 MCP 配置或已暴露的微信 MCP 工具，不能据此断言该版本完全没有内置 MCP。
- 本机 Codex 配置、可用工具、uv tool 和全局 npm 中未发现 `WaterTian/wechat-devtools-mcp` 或 `jiawei686/wechat-dev-mcp`。没有配置为本会话的 MCP。前者说明 Windows 和小程序支持；后者说明小程序和小游戏支持，均依赖开发者工具服务端口。项目本身 `compileType` 为 `miniprogram`，不是小游戏。
- 已通过官方 CLI 执行 `auto --project D:\数学研究平台开发\community-mobile\miniprogram --port 35542 --auto-port 9420`，CLI 返回 `auto`，游客 AppID，端口 9420 曾监听。临时目录安装 `miniprogram-automator@0.13.0` 并连接后，WebSocket 建立但 `App.getCurrentPage` 10 秒内未收到响应；未能取得模拟器页或运行时日志，不能把 CLI 返回成功记为整工程编译成功。
- 检查过程中工具活动窗口标题从 `math-community` 变为 `minigame-wechat`；该项目的使用状态不明。停止自动切换和操作，等待确认，避免干扰其他工作。

## 可重复检查

新增 `community-mobile/scripts/wechat-local-check.ps1`。在项目根目录执行：

```powershell
. .\enter-community-env.ps1
.\community-mobile\scripts\wechat-local-check.ps1
```

- 实际工程：微信原生 WXML 编译器检查 **16/16**，Node 检查业务 JavaScript **21/21**，退出码 0。
- 在系统临时目录造出一个独立的 `wx:else` 错误与一个 JavaScript 语法错误；脚本准确显示文件及错误并返回退出码 1。未修改项目源文件。
- `community-mobile/miniprogram` 执行 `node --test`：**36 passed、1 skipped**（实站可选用例）。
- 以上是模板编译和语法/逻辑检查，不能替代完整 GUI 编译、模拟器运行、运行日志或微信真机验收。

## 后续与同步

- 确认 `minigame-wechat` 是否有人正在使用；得到不影响其他工作的时机后，重新打开数学社区项目并排查自动化连接、实际编译与运行日志。若工具提供内置 MCP，应从 IDE 安全设置核实服务与授权；不将 token 写入仓库或工作记录。
- 代码和日志同步至独立 `community-local-baseline` 后仅在本机提交；车道表不属于该快照。服务器检出和正式研究库未更改。
