# L184-BT Android 软键盘预览阶段记录

2026-11-29；根据用户要求暂停编辑器，以下仅记录暂停前已完成部分。

- 环境：独立 Android 15/API 35 模拟器（1080×1920，420 dpi），Chrome 124.0.6367.219，Gboard 简体拼音；隔离合成库 `%TEMP%/community-l184-preview-ime-v1.sqlite`、18933 站点，独立 ADB 5063 和模拟器 5572。非实体设备。
- 引用回复初始文本和公式由 Playwright 填入；用 Android 触摸系统键盘逐键输入 `zhongwen`，候选中选择“中文”，浏览器观察到一条 `input`（`data=中文`, `isComposing=false`），未观察到 composition 事件。候选过程见 `preview-ime-pinyin-candidate.png`。
- 键盘打开时浏览器视觉视口高约 299 CSS px，实际触摸“整篇预览”后键盘收起，引用信息、首行公式与返回按钮可见，源码保留；切回编辑后仍保留内容。中文候选提交后再次通过触摸打开预览，正文及公式可见，见 `preview-ime-chinese-preview.png`。
- 本卡按新指示暂停，尚未完成本轮刷新恢复、表情、最终发表或真实设备验证；此前 BB 的独立模拟器路径不能作为本轮全部通过的证据。未测 CC98 相同条件性能。
- Playwright 已 detach、专用 ADB 转发移除、模拟器和本卡站点已关闭；合成库及截图保留。
