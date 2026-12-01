# L114 微信新闻投稿实际运行验收

2026-11-27，Windows，Node 22.23.2，Python 3.12/uv，微信开发者工具 Nightly 2.01.2601082、游客项目、基础库 3.18.1。仅隔离合成账号和临时 SQLite，无平台上传。

## 做了什么

`community-mobile/scripts/wechat-news-acceptance.mjs` 利用已打开的微信项目运行新闻投稿页面方法、读小程序渲染层文字，并访问隔离网站。开始前校验项目路径、页面、默认 8000 连接与空 `community.*` 缓存；测试结束仅当令牌和来源仍属于本轮合成会话时清除它，恢复 8000 并清空投稿页的输入。账号或来源在运行中变化时中止清理，不覆盖其他状态。每次生成独立合成来源和请求标识，可在同一隔离数据库重复执行。此脚本使用 CDP 调用页面方法，不冒称人工按键或稳定的微信 automator。

## 复验条件和命令

先确认 18954 未被占用，在工作区根目录的 PowerShell 启动一个仅供本次测试的站并保持窗口打开：

```powershell
. .\enter-community-env.ps1
Set-Location .\community-web
$env:SITE_ENV='test'
$env:DEMO_FIXTURES='1'
$env:COMMUNITY_DB = Join-Path $env:TEMP ("math-community-l114-" + [guid]::NewGuid().ToString('N') + '.sqlite')
$env:SESSION_SECRET='synthetic-l114-only'
$env:PUBLIC_ORIGIN='http://127.0.0.1:18954'
uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 18954
```

另开 PowerShell，在项目根目录运行；微信开发工具须已打开本项目，CDP 19222 为此项目、模拟器在新闻首页或投稿页且无 `community.*` 缓存。标志变量只应在确认上述隔离条件后设置：

```powershell
. .\enter-community-env.ps1
$env:COMMUNITY_L114_ISOLATED='1'
node community-mobile/scripts/wechat-news-acceptance.mjs
```

测试会在临时数据库创建合成投稿；结束后停止该独立站，切勿把该命令指向正式站或已有演示数据。脚本不会自行启动站点，也不会替用户核实 18954 上的服务身份。

## 实际结果

- 微信运行环境中，复用旧标识更改正文获得 HTTP 409；投稿页保留正文并显示冲突；主动查旧编号只显示不能证明当前稿件已提交。
- 另以新标识投稿相同来源，服务端实际去重；小程序保留正文并提示未作为新稿送出，渲染层文本也读到该提示。修改成另一合成来源后，真实提交新稿成功。最终脚本用随机来源连续执行通过；先前首次运行也在实际导航到投稿页后通过。确认弹窗的人手点击、断网场景和全部公式并非本次 GUI 验收范围，L113 有相关逻辑测试。
- 最终脚本 `node --check` 通过，三次完整复验通过；脚本改进时一次因测试页面停留在投稿页的前置条件拒绝运行，另一次复用页面的旧成功状态导致断言失败，随后已处理并复验。结束后检查：模拟器停留在清空的未登录投稿页，连接为 8000，`community.*` 缓存为空；18954 临时站已停止，原 8000 预览进程未停止。
- 本轮未改网站或 Flutter 业务源码，完整网站 197 项、小程序 271 项及跨端联验沿用 L113；Android debug 构建和 Flutter 完整测试沿用 L111。真实微信身份、体验版、真机、Mac/iOS、正式站待各自条件。

## 版本

原目录是 `community-mobile`，本地快照 `community-local-baseline` 与服务器检出均不自动同步。本轮脚本、README 和本记录已同步本地快照并核对 SHA-256；不推送、不发布、不改服务器。
