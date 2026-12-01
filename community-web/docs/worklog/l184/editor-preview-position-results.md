# L184-BR 窄屏整篇预览位置

2026-11-29，Windows；使用隔离 SQLite `%TEMP%/community-l184-preview-position-v1.sqlite` 与 `127.0.0.1:18935`。对照 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx`：预览和源码编辑区互相切换。本站原页面把完整预览放在附件列表之后，用户切换后往往要再滚动才能看到正文。

修改前在 Chromium 158 的 390×844 回复页实际暂存 8 个小文本附件，以键盘打开预览后，预览首段位于视口 y=838–899，仅顶端 6 像素进入屏幕；截图 `editor-preview-position-before-chromium-reply-390.png`。同时 1100×844 样例为 y=635–672。截图和位置为单次样例，受视口、滚动位置和字体影响。

只调整主题及回复模板中现有预览区与附件区的先后次序，预览紧接源码与公式区域，附件清单排在其后；复用原接口、切换脚本、源码和附件状态。`tests/test_editor_preview_position.py` 对三个入口的 DOM 次序先行复现 3 项失败；与数学源码、格式和附件专项共 44 passed，1 条既有依赖弃用提示。

修改后 `editor-preview-position-browser.js` 在 Chromium 158、Firefox 159，各 1100×844 和 390×844，分别测试普通回复、引用回复与新主题，每次实际暂存 8 个文件、以键盘切换预览，检查首段位于视口、数学公式、返回编辑的焦点与原文、附件保留及刷新草稿恢复。390×844 的普通回复首段分别位于 Chromium y=427–488、Firefox y=428–489；新主题分别为 y=736–797、y=734–795。双浏览器的窄屏普通回复还模拟预览接口 503，确认正文保留并能重试。截图为 `editor-preview-position-after-{chromium,firefox}-{reply,quote,topic}-{1100,390}.png`。脚本仅检查该固定样例，不保证任意长标题、缩放和屏幕均无需滚动。

`editor-preview-position-nojs.js` 在两浏览器 390×844 禁用 JavaScript，确认三个入口的源码框与预览不可用说明可见，并实际提交一条普通回复。首次用 Playwright `getByText` 未命中 `noscript` 子树，改用可见的 `noscript p` 后通过；无 JS 不能自动预览或保存草稿。屏幕阅读器、实体手机和软键盘遮挡未验。独立服务与浏览器已关闭，未部署；本卡之后未重跑全站，此前 L184-BP 的 769 项是在 BQ 和本卡修改之前。
