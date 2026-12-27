# CodeMirror 6

发帖、回复、协作笔记、实时文档、白板公式和题库校订等编辑入口共用此包。`analysis-worker.js` 在后台使用 Lezer 和站内 KaTeX，按源码位置标注语法问题。升级时一并发布 `codemirror.js`、`codemirror.css`、`analysis-worker.js` 和许可证。CodeMirror 负责文档、选区、输入法和撤销重做。本站保留原有 `sourceMarkdown` 表单字段、MathLive 插入，以及与阅读页共用的 KaTeX 预览。

`@codemirror/view` 为 6.44.2。其余依赖的精确版本和发布包完整性记录见 [npm 锁文件](../../../../frontend/codemirror/package-lock.json)。带入浏览器包的许可正文见 [LICENSES.txt](LICENSES.txt)。

正常启动网站时由 `/static` 提供已构建的文件。更新资产时，在 `community-web/frontend/codemirror` 用 Node 22 运行以下命令。构建同时收集实际进入浏览器包的第三方许可证。

```powershell
npm ci --ignore-scripts --no-audit --no-fund
node --test intelligence.test.mjs
npm run build
```

来源：[CodeMirror API](https://codemirror.net/docs/ref/) · [编辑器视图发布包](https://www.npmjs.com/package/@codemirror/view/v/6.44.2) · [Markdown 支持发布包](https://www.npmjs.com/package/@codemirror/lang-markdown/v/6.5.3)。
