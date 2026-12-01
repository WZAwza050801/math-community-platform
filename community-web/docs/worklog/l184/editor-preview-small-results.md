# L184-BS 小高度预览可见性

2026-11-29，Windows；独立合成库 `%TEMP%/community-l184-preview-small-v1.sqlite` 与 `127.0.0.1:18934`。参考 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 源码与预览互相切换的布局；未复制代码。

L184-BR 后继续检查更小视口：320×568 的引用回复按键打开预览后，Chromium 158 的首段从 y=571 开始、Firefox 159 从 y=567 开始，首行位于屏幕底部之外；预览按钮和焦点可见。`editor-preview-small-browser.js` 在修改前按验收条件复现失败，截图 `editor-preview-small-before-{chromium,firefox}-quote-320x568.png`。

`content-preview.js` 在预览成功、按钮仍处于可见视口且焦点未移到其他控件时，必要时仅向下滚动到首行，滚动距离不使按钮移出屏幕；不改变焦点和正文。预览按钮不在当前屏幕时不主动把用户拉回。该功能只应用于发主题和回复的切换预览，不影响本人记录页的独立预览按钮；静态脚本引用更新版本以避免旧缓存。

双浏览器在 320×568 和 390×360 各验证普通回复、引用回复、主题的键盘打开、首行、按钮、焦点、返回编辑及原文保留。320×568 引用回复首段位置变为 y=528 起，按钮仍在视口内；样例和截图 `editor-preview-small-after-{chromium,firefox}-{reply,quote,topic}-{320x568,390x360}.png`。390×360 是短视口模拟，不是系统软键盘。`editor-preview-small-formula.js` 在 320×568 验证普通和 CSS `zoom: 2`、长块公式自身横向滚动、按钮和源码；CSS 缩放不是浏览器缩放或无障碍字体设置。

`editor-preview-small-race.js` 延迟预览请求，用户先滚离按钮再放行，确认不会把用户拉回；为排除页面收缩导致浏览器自动调整，测试添加尾部空白并关闭滚动锚定。`editor-preview-small-failure.js` 模拟 503、重试和旧响应迟到，确认输入保留与旧预览失效。另用 `editor-preview-small-regression.js` 在两个浏览器的 1100×844／390×844 重走三个入口、8 个附件、焦点、刷新与失败重试。所有脚本、截图均为合成账号及本机浏览器结果；未做实体手机软键盘或屏幕阅读器验收。

`node --check site_app/static/content-preview.js` 通过；编辑器位置、格式、数学源码附件及文件上传专项 44 passed。包含本卡及 BQ/BR 的网页全站 `uv run --locked --no-sync pytest -q --tb=short` 为 783 passed、923.97 秒，均有 1 条既有依赖弃用提示。独立服务和本卡浏览器已关闭，未部署；先前 769 项全站结果属于更早的 BP 代码。
