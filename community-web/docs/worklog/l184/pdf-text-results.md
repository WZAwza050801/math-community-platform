# L184-CC PDF 阅读文字层

2026-11-30；W21，评论编辑器继续后置。本卡仅调整既有 PDF 阅读器及本地 PDF.js 文字层样式。

- 对照 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/buttonConfig.json` 核对附件入口；其按钮配置没有提供本站受限附件阅读方案。本站复用已有 PDF.js，未复制 CC98 代码。
- 既有阅读器只绘制画布。现在采用已引入的 PDF.js 6.5.438 `TextLayer`，逐页在画布上方构造可选文字；保留翻页、缩放、下载和逐次授权核验。文字提取失败时保留画布与下载，告知用户无法选择文字；切页时清空旧文字，失权或页面隐藏时清空画布与文字并取消进行中的提取。新文字先在脱离页面的容器中生成，只有当前代次仍有效才挂入页面。
- 文字层样式来自 Mozilla PDF.js v6.5.438 的 `web/text_layer_builder.css`，保留文件内版权和 Apache-2.0 许可声明；本地文件及 SHA-256、现有 PDF.js 包来源和许可见 `site_app/static/vendor/pdfjs/README-community.md`。未启用 PDF 脚本、XFA 或批注交互。
- 以 `%TEMP%/community-l184-pdf-text-v1.sqlite` 和 18924 隔离站，`pdf-text-browser.js` 通过真实上传、暂存预览、移除、重新上传及发表后的 PDF 链接，核对 Chromium/Firefox 的 1100×844 与 390×844、三页中文文本、鼠标拖选、翻页和 125% 缩放；Chromium 两宽度还实际执行复制并读取系统剪贴板，Firefox 验证选择内容但未读取剪贴板。隐藏、移除后均检查旧文字节点和当前选择消失。截图 `pdf-text-{chromium,firefox}-{1100,390}.png`。
- `pdf-text-switch-browser.js` 两浏览器两宽度检查切换账号后画布和文字清除、原账号恢复后重新显示；脚本合成 focus 事件，不等于手机后台实际生命周期。`pdf-text-pending-browser.js` 通过真实待审回复、作者和站务两类入口、访客拒绝及审核通过后旧入口失效验证文字层；`pdf-text-failure-browser.js` 注入可控提取失败和延迟完成，检查保留下载、隐藏后迟到文字不出现。以上不修改生产脚本来制造故障。
- `pdf-text-math-sample.tex` 经本机 XeLaTeX 禁止 shell escape 编译为独立合成样本；两浏览器验证数学符号、旋转文本以及形似 HTML 的文字仍为文本，不生成图片或脚本节点。提取结果中上下标、分数与矩阵的线性顺序不等于原 LaTeX；图片扫描件无 OCR，不能保证所有 PDF 的复制顺序、字体映射或无障碍阅读。`pdf-text-security-browser.js` 在两浏览器复验损坏文件、超大图片及 PDF 动作样本，保留下载且没有弹窗。
- PDF、附件及回复可见性相关自动测试 65 passed、1 条既有依赖弃用提示；`node --check site_app/static/pdf-preview.js` 通过。旧浏览器验收脚本使用泛化 `canvas` 选择器，PDF.js 文字测量现在会额外创建 canvas；本卡脚本使用 `[data-pdf-canvas]` 明确选择页面画布。没有重跑网页全站；上次全站 783 项早于本卡。
- 未验屏幕阅读器、实体手机、真实复杂论文或所有 PDF 字体/旋转方式；静态文字层不能替代结构化 PDF 无障碍阅读或数学源码。旧小程序、App 与原附件下载接口未改变。首次 XeLaTeX 输出目录参数写法失败，改用分离参数后成功。7 份失败试验留下的暂存样本通过 `pdf-text-cleanup.py` 在确认本卡隔离库和账号后删除；已发表的合成回复保留于隔离库。18924 与本卡浏览器已关闭，未部署。
