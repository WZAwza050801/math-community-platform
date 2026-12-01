# L60 网页讨论公式排版

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22、Chrome；只使用隔离 SQLite 和合成数据。

## 修改

- `community-web/site_app/static/vendor/katex/`：保留 npm `katex@0.19.1` 的本地 JavaScript、CSS、字体和 MIT 许可证，不依赖 CDN；来源与完整性信息在该目录 README。
- `community-web/site_app/templates/base.html`、`discussion.html`、`static/math-render.js`、`static/site.css`：仅对讨论页面已由服务端分出的行内 `\(…\)` 和块级 `$$…$$` 公式排版；每个成功渲染的公式都可展开原文。无法排版时保留原文与提示；JavaScript 或资源不可用时保留服务端原文。禁用可信输入命令，限制尺寸与宏展开，每个公式独立宏环境。
- `community-web/tests/test_math_web.py`、`community-web/README.md`：校验资源可用、源码回退、HTML 转义、金额和代码字面值；记录使用方式和边界。

## 验收

- 使用项目环境运行 `uv run --locked pytest -q`：**87 passed**，1 条既有 Starlette 弃用提示。专项测试检查本地资源、源码回退和 HTML 转义。
- 用隔离 Chrome 和 `http://127.0.0.1:8998` 的临时合成站打开讨论 102 第 3 楼：行内求和与长矩阵成功排版并生成 MathML，`\badcommand{x}` 保留源码及提示，`$100` 和代码 `card_uid` 保持字面值。360px 视口下页面宽度 360px，长公式区域独立横向滚动；点击“查看源码”后可见原文，按钮 `aria-expanded` 为 `true`。截图存于系统临时文件 `math-community-L60.png`，不是持久交付物。测试恶意 `\href{javascript:…}` 未生成链接或脚本。控制台仅有既有 favicon 404。测试后关闭独立浏览器及临时服务。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同账号、同楼层、同问题及撤回前后三端状态一致。本轮未修改移动端代码，完整移动测试和 Android 构建沿用 L57。

## 边界与交接

网页讨论的公式已排版；编辑前预览、真实论坛与主站同引擎比较、图片/PDF 授权与预览、小程序和 Flutter 数学公式实际排版仍未完成，W21/F11 不能整体标记完成。当前支持已有解析器识别的两类分隔符；行内代码中的 `$$…$$` 尚需核对是否被错误识别。无障碍读屏和其他浏览器/真机需要各自实测。真实来源内容和公式正确性须人工核验。

用户 8000 进程未重启；旧 Python 进程需在方便时重启才能保证使用最新页面和后端。项目代码及本记录经逐项核对同步至独立本地 Git 快照，提交号见车道；未推送、发布或触及正式研究库。
