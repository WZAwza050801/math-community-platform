# PDF.js

本目录为 Mozilla [PDF.js](https://github.com/mozilla/pdf.js) 的 `pdfjs-dist` **6.5.438** legacy 构建及其 CMap、标准字体、WASM 资源。来源是 npm 官方注册表的 `pdfjs-dist-6.5.438.tgz`，包 SHA-512（base64）：`vg8Pw1x+AFKy4AMDvhuWl5cOYV8d698UoEANoFFhc79hqXDnZQqnOXoxw3HG907WHOg1JYOvLhP756boddFxpA==`。软件许可为 Apache-2.0，见版本目录的 `LICENSE`；资源子目录保留各自的许可证。版本目录中的三个 `*.min.js` 与上游相应的 `*.min.mjs` 字节完全相同，仅改扩展名，以便 Windows 静态服务正确返回 JavaScript MIME 类型。

站内阅读页使用显示层和 worker，自行提供简化界面，不加载上游完整查看器或其 PDF 脚本执行层。调用时关闭 `isEvalSupported`、XFA 和 scripting，页面禁用 PDF 注释交互，仅按需渲染一页，并通过站内附件接口重新鉴权。使用固定版本和本地资源，不调用外部 CDN。版本 6.5.438 包含对上游 [2024 年](https://github.com/advisories/GHSA-wgrm-67xf-hhpq)和 [2026 年](https://github.com/advisories/GHSA-hq66-cqwq-w95j) PDF 脚本执行问题的修复；后续升级须重新核对安全公告与资源许可。

文字层样式 `6.5.438/text_layer_builder.css` 直接取自 [PDF.js v6.5.438](https://github.com/mozilla/pdf.js/blob/v6.5.438/web/text_layer_builder.css)，保留文件内版权和 Apache-2.0 许可声明，SHA-256 `5b21bcb7d703cae5b8eebf9c8579435409aaf351b62e7518327ada60bdd0946f`。站点调用同版本 `TextLayer` API，只实现逐页文字选择，并继续关闭脚本、XFA 和批注交互。提取质量取决于 PDF 文本编码；图片扫描件不能因此获得 OCR，屏幕阅读器实际效果尚未验收。

上游当前将 legacy 构建的 Chrome 125+ 列为支持范围；本项目此前在 Android 15 模拟器的 Chrome 124 上实测画布，旧版本并非上游承诺的兼容范围。无法加载或解析时显示错误和下载入口；PDF 的注释交互尚未实现。
