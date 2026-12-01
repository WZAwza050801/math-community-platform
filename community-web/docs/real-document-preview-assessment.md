# 真实论文附件与网页预览评估（L184，2026-11-29）

本次在本机隔离数据中使用 Hadrien Mary 的博士论文原文件，来源为 [hadim/phd_thesis](https://github.com/hadim/phd_thesis/tree/3e802d7ae85914b21ec4fb244a6d27217f501028)，固定提交 `3e802d7ae85914b21ec4fb244a6d27217f501028`。作者在仓库 README 中声明作品采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)；保留作者、出处、许可及版本。原论文文件只存于本机临时目录，不作为本站默认素材或代码依赖分发。

样本是作者实际发布的论文，而非为本测试生成的文档：`thesis.docx` 12,971,095 字节，SHA-256 `a4a5e65eb4d89045f267918978abda2b3992f695c6c2f794a1763cec848ca48a`；`thesis.tex` 277,572 字节，SHA-256 `f564c6bc4d6ac87f2c8ec6ed5dc8d01fbbb012efe15acb8e6c6be33869d50c95`。本地临时文件为 `%TEMP%/community-l184-real-documents-v1/thesis-from-git.docx` 和 `thesis.tex`。因直接访问 raw 文件连接失败或停滞，通过 Git 按固定提交读取文件；未更改上游内容。

## 站内实际流程

在旧版代码建库并升级的隔离副本上，Chromium 1100px 和 390px 分别从网页回复编辑器选择这两个文件，等待上传、发表并实际触发两个下载；均通过。站点当前对 DOCX 和 TEX 返回下载，而不是站内网页预览。脚本 `worklog/l184/real-documents-browser.js`；截图 `real-documents-post-{1100,390}.png`。此检查不是微信/App 或手机真机验收。

## 独立转换试验

只对上述许可明确的已知样本、在本机独立临时目录试用系统 Pandoc 3.11：

```text
pandoc --sandbox --from=docx --to=html5 --math-method=mathml --extract-media=docx-assets --standalone thesis-from-git.docx -o thesis-docx-with-assets.html
pandoc --sandbox --from=latex --to=html5 --mathml --standalone thesis.tex -o thesis-tex-preview.html
```

DOCX 原始 XML 含 130 个 Office 公式节点、63 个图形；转换 HTML 含 130 个 MathML 节点和 63 个图片引用。复制抽出的媒体文件到隔离 HTTP 目录后，两种宽度浏览器中 63 张图均加载。单次本机转换约 0.76 秒；节点和加载数量不等同于逐式、分页或排版正确。

TEX 单次转换约 1.16 秒，HTML 含 131 个 MathML 节点和 63 个图片引用；只上传单独 TEX 时 63 张依赖图片均缺失，真实项目还可能依赖宏、宏包、参考文献和其他文件。TEX 命令输出有 `--mathml` 弃用提示，若后续继续研究应改用 `--math-method=mathml`。两种结果见 `worklog/l184/{docx-evaluation,tex-evaluation}-{1100,390}.png`。转换输出和完整论文只用于隔离测试；浏览器阻断非本机请求。

该试验说明转换有可行性，也说明不能直接把结果当作可靠预览：仍需评估公式和图表的语义/排版保真、超长文档的内存及耗时、文档引用的安全处理、文件与资源的授权、HTML 清理、资源和 CPU 限额及隔离执行。Pandoc 的 `--sandbox` 是本次试验的一项限制，不等于生产环境安全方案。尚未把转换器、生成 HTML 或第三方论文接入本站，也未实现 DOCX/TEX 网页预览；当前下载行为保持不变。
