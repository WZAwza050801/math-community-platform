# L127 发表和引用的会话保护

2026-11-27；Windows，Python 3.12 / uv，Node 22.23.2，Flutter 3.50.1 / Dart 3.14.0。只使用临时 SQLite 和合成账号；没有上传、发布或更改服务器及正式研究库。

## 修改与范围

- `community-web/site_app/writes.py`、`templates/compose.html`、`templates/reply.html`：网站发表证明和引用回复表单校验当前会话；Cookie 调用对应的发表和回复 API 时需要 `X-CSRF-Token`，现有 Bearer 令牌调用保持不变。换账号后提交旧页面会被拒绝，保留正文和图片标识，并提示核对当前账号后再次提交；新页面令牌不依赖本机图片上传功能。提交页面禁止缓存。
- 新增 `community-web/tests/test_writing_csrf.py`；更新 `tests/test_html_flow.py`、`tests/test_user_image_upload.py` 中真实表单的提交方式。`community-web/README.md` 说明使用方式和覆盖范围。
- 这只覆盖发表和引用回复，不表示所有账号、举报或站务写操作都完成了同样的保护；需按现有契约和实际使用方式继续核查。

## 验证

- 在 `community-web` 中依次执行 `. ..\enter-community-env.ps1`、`$env:PYTHONUTF8='1'`、`uv run --locked pytest -q`：216 passed，1 条既有 Starlette/httpx 弃用提醒。随后补充了失败请求不写入数据库的断言，单独执行 `uv run --locked pytest -q tests/test_writing_csrf.py`：5 passed，同一条提醒。断言覆盖 Cookie 缺失或错误令牌、跨账号旧表单、保留草稿、带正确令牌重试、重复提交、Bearer 客户端、无效 Bearer 和未验证账号。此前一个全量运行在旧版测试数据尚未加入令牌时得到 3 failed；更新相关测试后全量通过。最初一次启动环境脚本路径写错，随后使用正确路径重新执行。
- 在项目根目录执行 `. .\enter-community-env.ps1`、`node community-mobile/scripts/joint_acceptance.mjs`：返回 `ok: true`，小程序与 Flutter 的两项隔离联验通过，同一测试账号的发表和阅读、问题与来源一致；特例没有改变原问题总体状态。没有在本轮重跑小程序、Flutter 全套或 Android 构建；最近全套结果见 L126。
- 本轮使用 TestClient 与跨端客户端测试，未进行新的真实浏览器或微信真机点击。运行中的 8000 和 8998 服务未重启，因而尚未加载本次服务端保护；已有打开页面也应在服务更新后刷新。

## 交接

本次代码、测试、网站 README 与本记录逐项同步到独立 `community-local-baseline` 并本地提交；提交号见根目录车道和进度表，二者不在该 Git 快照。服务器是独立检出，不会自动同步。正式微信身份、真实论坛、实体设备及 Mac/iOS 仍须各自验收。
