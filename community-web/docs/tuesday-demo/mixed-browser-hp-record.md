# L184-HP：混排主题浏览器阅读

2026-12-01。只读当前 `community-web` 工作区，以系统临时合成 SQLite 和随机回环 HTTP 端口启动独立测试站。三个合成测试账号通过 API 投稿、审核和引用；浏览器登录普通读者并检查实际渲染、下载和撤下。没有操作活动 v6/v7、L188、评论编辑器、移动端或真实数据。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W3/A2 混排阅读 | 同一主题显示中文、公式、表情及附件 | 待审主题和附件的匿名 API 均 404；站务批准后两种视口看到中文，KaTeX 已渲染，点击“查看源码”可见原式，表情实际加载且有替代文字 | Windows、Python 3.12.13、独立合成 SQLite、Chrome 158.0.8127.37 无头、1100×844 / 390×844 模拟视口 | [脚本](mixed-browser-hp-run.py)、[浏览器操作](mixed-browser-hp-browser.py)、[桌面截图](mixed-browser-hp-5471122e-1100.png)、[窄屏截图](mixed-browser-hp-5471122e-390.png) | 输入及审核经 API 建立，不是浏览器编辑器、预览或实际活动 v6 验收；真机及真实身份待验 |
| W3 附件与引用 | 下载文件字节一致，公开引用可返回原楼 | 实际点击附件链接下载合成 TEX，文件名及内容与暂存一致；待审引用 API 不显示，审核后浏览器点击引用链接到第 1 楼 | 同上，真实浏览器下载但仅一个合成 TEX | [结果](mixed-browser-hp-5471122e-result.json)、[窄屏截图](mixed-browser-hp-5471122e-390.png) | PDF、DOCX、20 MB、上传重试、原生微信附件和旧 App 大文件不由此证明；引用摘录显示源码而非重新渲染，原楼显示实际公式与表情 |
| W7/A2 撤下恢复 | 站务撤下后正文和附件不可读，恢复后可读 | 每种视口均使用站务 API 实际撤主题；浏览器刷新详情及附件请求均 404；恢复后详情 200、附件字节一致。两视口无页面级横向溢出及 JS 异常 | 同上，已登录读者，合成站务；独立测试进程 | [结果](mixed-browser-hp-5471122e-result.json)、[运行日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/8edb09e72885bea3e9cdf17128ddc6e2/output.log) | 未检查已打开页面实时撤权、跨服务缓存、搜索和通知；不代表安全回退已通过；实体设备、真实身份和活动站待验 |

运行命令，工作目录为 `community-web`：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.\.venv\Scripts\python.exe docs/tuesday-demo/mixed-browser-hp-run.py
```

首次两次浏览器步骤结束后因 Windows 临时 SQLite 仍被连接持有而清理失败，不能作为成功结果：[首次日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/c9af2fc8b7eca4b3b5c56c47814a1fe4/output.log)、[第二次日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/c80eff7497ba16509668879aca7ed587/output.log)。脚本关闭自身连接并在测试服务器停止后回收连接；最终运行成功清除临时库。前两次失败残留的两份合成库及四张临时截图已单独清理，没有删除其他数据。

本次四个核心文件运行前后摘要一致，详见结果 JSON；这不是完整工作树、模板和静态资产的冻结证明。脚本 SHA-256：运行器 `96D5ED92F0534DE2AF907060131E295D89D71998A7ED92EEDDE6EBFAE81011C6`，浏览器脚本 `38D99FC7341C8E4A2DD0838DFE5C1520A964D2C1747844206F6F9E1932621530`；结果 `CD404FD97E6692B107F5C5093FFDA0AE48194E19BFD7698886548E8E40EB4A2C`。本项不代表两条路径已整体通过或正式环境可开放。
