# 小程序公式渲染资源

- `katex.js`、`KATEX-LICENSE` 和字体来自 npm `katex@0.16.47`（MIT）；npm 包完整性为 `sha512-Eeo8Ys1doU1z+x8AZsPpQu+p/QcZBI5PeOo7QGQdy2x2m0MU/hYagBbGOmXwr5KVbEfVuWv9LpnQWeehogurjg==`。`katex.js` 的 SHA-256 为 `A29D2961D3146DE5949D78AC7C1A9D93AE54955BAD22A6DB4FBE836E88E8BF48`。
- `adapter.js` 和 `katex.wxss` 源自 npm `@rojer/katex-mini@1.3.4`；包元数据声明 ISC，作者和原始声明保存在 `adapter-package.json`，npm 完整性为 `sha512-/Ln3PSH/DKUU3+nqLh4j9Ge0MFVqgPvg374GPxWPJaE2uQP9S/UNIjqpbX5Ya/u9QkgaUkNbxmp/fZHH7zQF2Q==`。上游 npm 包未附独立 LICENSE 文件；公开分发前需核对完整授权与署名要求。
- 唯一 JavaScript 改动是把适配器的 `require("katex")` 改为 `require("./katex.js")`。样式保留上游结构，将原 20 组远程字体地址替换为 `katex@0.16.47` 的 WOFF2 内嵌数据，不访问上游字体 CDN。
- 使用 `utils/math_render.js` 控制不可信命令、尺寸、宏展开、源码回退及页面渲染数据预算。上游把部分图形转成 SVG data URI；微信开发者工具、iOS/Android 微信对此资源、字体及 `rich-text` 的实际显示仍须分别验证。
