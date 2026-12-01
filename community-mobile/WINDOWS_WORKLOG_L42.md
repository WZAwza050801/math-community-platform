# L42 小程序开放问题列表分页

日期：2026-11-26。Windows，Node 22.23.2，Python 3.12 / uv；只使用隔离网站和合成 SQLite。

## 修改

- 小程序开放问题页接入现有 `/api/v1/problems` 的 `nextCursor`；支持列表刷新、底部自动加载及“加载更多”按钮。已加载问题在下一页网络失败时保留并可重试；重复触底不会同时重复发送，问题编号去重，点击使用对应永久编号进入详情。
- 刷新或离开页面后忽略旧响应；切换服务时清空旧服务的数据并要求刷新。游标快照失效时清空列表并提示刷新，异常数据、重复游标和空状态分别给出明确处理。问题状态与来源仍以详情接口为准，不把特例进展认作原问题已解决。
- 修改 `community-mobile/miniprogram/pages/problems/index.js`、`index.wxml`、`test/problem_pagination.test.js`、`test/read_model.test.js`、本记录及根目录 L42 车道。

## 验收

- 根目录加载 `. .\enter-community-env.ps1`，在 `community-mobile/miniprogram` 运行 `node --test`：**58 passed、1 skipped**；跳过项为 opt-in 实站测试。测试覆盖下一页失败重试、重复触底、乱序响应、页面退出、快照失效、服务切换、重复游标、异常响应以及后续页点击原编号。
- 同一命令中的实站用例启动独立合成网站，在其临时 SQLite 增加 23 条合成问题，共 25 条；小程序页面真实请求第一页 20 条及下一页 5 条，编号不重复，第二页后无游标；原题 Q-A 详情仍为 `pending_verification`。这是页面逻辑对真实本机 API 的验证，不是微信 GUI 模拟器验收。
- 根目录 `.\community-mobile\scripts\wechat-local-check.ps1`：16 个 WXML 与 21 个 JavaScript 检查无错误。微信开发者工具当前活动窗口为另一项目 `pz-wx-catalog-de43`，未切换或操作；完整 IDE 工程编译、模拟器页面、真机手势和读屏仍待验证。
- 本轮未修改 Flutter、依赖锁或 Android 构建；App 当前构建与验收见 L41。实体 Android 与 iOS/Mac 仍待各自设备或平台。

## 同步

上述小程序源码、测试及记录逐项哈希核对后同步至独立 `community-local-baseline`，提交号见根目录 L42 车道。未推送、未改服务器检出或正式研究库。
