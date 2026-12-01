# L62 网页发表前公式预览

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22、Chrome；隔离 SQLite、合成账号和内容。

## 修改

- `community-web/site_app/main.py`：新增只用于预览的 `POST /api/v1/content/preview`，使用讨论页同一 `parse_blocks` / `render_blocks`，不写入数据库，响应 `private, no-store`。正文上限 5 万字符，请求字节上限 40 万；拒绝无效结构、无效 Unicode 和过深 JSON。
- `site_app/templates/compose.html`、`reply.html`、`posts.html` 以及共用 `math_assets.html`、`content_preview.html`：发表证明、引用回复、退回修订分别提供不触发表单提交的预览按钮。
- `site_app/static/content-preview.js`、`math-render.js`、`site.css`：共用本地 KaTeX 排版；后续编辑使旧预览失效，异步旧响应不能覆盖新输入，网络或旧服务不支持预览时保留正文。公式失败保留源码，未经信任的输入按现有安全设置处理。
- `community-web/tests/test_math_web.py`、`community-web/README.md`：覆盖预览与实际公开回复的解析结果一致、无数据库写入、禁缓存、输入限制、转义及三个表单入口；记录启动与限制。

## 验收

- Windows 项目环境运行 `uv run --locked pytest -q`：**98 passed**，1 条既有 Starlette 弃用提示；针对预览的测试先复现缺失功能，再验证实际回复的内容与预览一致。过深 JSON 的测试断言先误以为只能返回 400，后修正为接受 400 或 422 并重跑全量。
- 在隔离 Chrome 360px 页面输入块级公式、非法公式、代码、金额和 HTML 注入样例：成功公式排版，非法公式保留原文，无注入图片，页面无整体横向溢出。模拟慢响应后继续输入时旧预览保持隐藏；模拟离线时提示不可预览且草稿仍在。控制台仅有既有 favicon 404。测试后关闭临时浏览器和站点。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同账号、问题、楼层、来源及证据撤回状态跨端一致；本轮未改移动代码，移动端全量测试和 Android debug 构建沿用 L61。

## 限制与同步

预览仅是本地站点内功能，真实论坛的公式引擎一致性、图片/PDF 权限、微信 GUI 和真机、移动端实际数学排版仍待验。无 JavaScript 时预览不可用，但表单仍可提交；仅有标题的外部来源真实性仍需人工核验。当前用户 8000 演示进程为旧后端，预览请求会提示不可用并保留正文，需方便时重启后使用。

相关原工程文件逐项核对后同步独立 `community-local-baseline`，提交号见车道；无推送、正式发布或服务器/正式研究库改动。
