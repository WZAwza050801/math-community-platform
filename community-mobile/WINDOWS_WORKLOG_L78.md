# L78 微信本机模板与样式编译检查

日期：2026-11-27；Windows、Node 22.23.2，微信开发者工具 Nightly 2.01.2601082 自带 `wcc.exe`、`wcsc.exe`；只读现有工程并使用临时合成工程。

## 修改

- `scripts/wechat-local-check.ps1`：原有 WXML 编译和 JavaScript 语法检查之外，增加项目 WXSS 原生编译及引用检查；打印各类型文件数量，样式编译失败时输出错误并返回非零。工具路径可通过参数覆盖；脚本以 UTF-8 BOM 保存，兼容 Windows PowerShell 5.1 对中文工具路径的读取，并处理原生编译器 stderr。
- `scripts/test-wechat-local-check.ps1`：创建隔离临时小工程，分别检查有效输入、损坏 WXML、损坏 WXSS、损坏导入样式、缺失导入及损坏 JavaScript。测试目录只在核对位于系统临时目录且名称符合前缀后清理。
- `miniprogram/README.md`：补充复跑方法，以及 MCP 的 `compile` 实际调用 CLI `preview`、可能影响现有开发者工具项目的边界。

## 验收

- 根目录 `. .\enter-community-env.ps1` 后执行 `community-mobile\scripts\wechat-local-check.ps1`：**16 个 WXML、2 个 WXSS、26 个 JavaScript，错误 0**。
- 执行 `community-mobile\scripts\test-wechat-local-check.ps1`：有效项目通过；损坏模板、损坏样式、损坏或缺失样式引用及损坏脚本均返回非零并标识类型。新增 WXSS 回归在改动前复现错误样式被判为成功，改动后通过。
- 同样的两条命令在 PowerShell 7 和 Windows PowerShell 5.1.26100.9818 分别通过；期间修复了 Windows PowerShell 5.1 读取无 BOM 中文脚本及原生工具 stderr 的问题。
- 网站、小程序业务、Flutter 和 Android 源码未变；其完整测试与构建沿用 L77。本轮未触发 MCP 的预览、上传、发布或开发者工具项目切换。

## 限制与交接

这些命令只验证本机编译器处理模板、样式及 JavaScript 语法，不等于微信开发者工具的完整工程编译、模拟器页面、运行时日志、真机或分享验收。当前 IDE 窗口仍是其他项目；数学社区 GUI 编译和自动化闭环需要切换到本项目后单独验证。真实 AppID、微信登录与真机另待验证。数学总体证据发生冲突时如何标记及裁决仍是产品决策，本轮未修改数学结论。

本轮文件需逐项同步至独立 `community-local-baseline` 并本地提交；原工程和服务器检出不会自动同步，未推送或发布。
