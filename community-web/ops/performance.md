# W34：本机合成数据公开读负载

- 日期：2026-11-26（Asia/Shanghai）
- 结论：Windows 本机合成站点子项达到网站手册 V14 的暂定 p95 与 HTTP 5xx 门槛；真实论坛、预发布容量和数据库锁等待仍未验收。

## 测试范围与复现

- 服务：`community-web` 0.1.0，Python 3.12.13、uv 锁定依赖、Windows 11 build 26200，20 个逻辑 CPU；Uvicorn 单进程，服务和回放客户端运行在同一台机器。
- 代码指纹：`f037cfd8f534cec40d592d2589fcaa0e5e7d95be1ae9f68dc8bb6ace906e8f45`。指纹覆盖 `site_app/`、`pyproject.toml` 和 `uv.lock`。
- 本地快照：本次 `ops/` 四项材料已按 SHA-256 核对后同步到独立 `community-local-baseline` 并本地提交；未推送。原工作目录与快照仍是两份独立目录。
- 数据：独立临时 SQLite，319,488 bytes；7 users、4 communities、16 topics、26 posts、4 news、2 problems、3 sources。回放前后各表行数一致。
- 服务仅绑定 `127.0.0.1`，设置 `SITE_ENV=dev`、`DEMO_FIXTURES=1`，没有连接正式研究库、服务器或 Discourse。回放只发公开 GET。
- 首读样本是在服务进程就绪后、该端点预热前每端点请求一次；它不是操作系统或 SQLite 冷启动。随后逐端点预热，再以 20 个 worker 轮转四端点 300 秒；每请求超时 10 秒。分位数使用 nearest-rank 算法。
- 回放器会扫描每个首读、预热、负载及论坛降级响应，查找 `PRIVATE-FIXTURE-ONLY`、`HIDDEN-TITLE-113`、`WITHDRAWN-SECRET-TITLE`、`FLOOR11-SECRET`。共检查 28,601 个响应体，未发现标记。

在项目根目录启动隔离服务（若重复回放，给临时数据库文件换一个新后缀）：

```powershell
. .\enter-community-env.ps1
Set-Location .\community-web
$env:SITE_ENV = 'dev'
$env:DEMO_FIXTURES = '1'
$env:COMMUNITY_DB = Join-Path $env:TEMP 'community-w34-replay-20261126-a.sqlite'
$env:PUBLIC_ORIGIN = 'http://127.0.0.1:8765'
uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 8765 --no-access-log
```

在另一个 PowerShell 窗口使用相同的 `COMMUNITY_DB` 路径运行：

```powershell
. .\enter-community-env.ps1
Set-Location .\community-web
uv run --locked python -m ops.performance_smoke `
  --base-url http://127.0.0.1:8765 `
  --duration-seconds 300 `
  --concurrency 20 `
  --database-path "$env:TEMP\community-w34-replay-20261126-a.sqlite" `
  --output ops/performance-run-2026-11-26.json
```

回放器拒绝非 loopback URL。结束后在服务窗口按 Ctrl+C。隔离 SQLite 放在 `%TEMP%`，不要复用已有文件，否则首读数据不再代表新进程的首次访问。上述示例文件名若已存在，两个窗口都换成同一个新后缀。

## 结果

实际回放 300.12 秒、20 并发，共完成 28,590 次热读。每个 HTTP 响应均为 200；另有 1 次 `RemoteProtocolError` 传输异常，没有 HTTP 响应，计入请求错误。总请求错误率为 1 / 28,590 = 0.0035%；HTTP 5xx 为 0 / 28,590 = 0%。

| 端点 | 请求数 | p50 | p95 | 请求错误 | HTTP 5xx | 响应体 p50 / 最大 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 首页 `/api/v1/home` | 7,147 | 107.08 ms | 617.69 ms | 1（RemoteProtocolError） | 0 | 3,726 / 3,726 B |
| 专题 `/api/v1/communities` | 7,147 | 134.86 ms | 655.27 ms | 0 | 0 | 694 / 694 B |
| 问题 `/api/v1/problems/Q-A` | 7,147 | 123.15 ms | 645.78 ms | 0 | 0 | 1,632 / 1,632 B |
| 搜索 `/api/v1/search?q=数论` | 7,149 | 131.44 ms | 637.07 ms | 0 | 0 | 718 / 718 B |

V14 暂定门槛为各端点 HTTP p95 ≤ 1 秒、非预期 HTTP 5xx < 1%。四个端点均达到；单次传输异常已单独披露，不能误读为零错误。

首读（每端点 n=1）：首页 105.46 ms、专题 8.47 ms、问题 7.25 ms、搜索 14.45 ms。该单样本只供对照，不作为稳定分位数。

### 论坛不可用时的可见性

使用演示专用 `X-Demo-Forum: down` 请求，不停止或改动任何真实论坛：

| 请求 | 结果 |
| --- | --- |
| `/api/v1/home` | 200；2 条本地新闻可读；`topicsState=unavailable`；热帖列表为空 |
| `/api/v1/problems/Q-A` | 200；Q-A 档案仍可读 |
| `/api/v1/discussions/102?postNumber=3` | 503；错误码 `forum_unavailable` |

三项符合当前预期降级行为；公共响应未含上述私密夹具标记。

## 限制与后续

- 这是同机、小型合成数据基线，不代表校园网、真实用户行为、服务器并发容量或论坛服务性能。
- W34 计划还要求真实论坛延迟/限流样例、数据库锁等待、论坛批量核验次数和旧数据回收测量。本机没有真实 Discourse 凭据或预发布环境，这些指标未测；不能据此宣称 W34 全卡完成。
- 一次 `RemoteProtocolError` 需要在预发布或重复回放中观察；当前总体传输错误率约 0.0035%，未触发 HTTP 5xx 门槛。当前 p95 未暴露需要本轮改索引或批量读取的瓶颈，因此没有修改应用查询。
- 该回放只检查 API JSON 公开读路由，不替代浏览器视觉、新闻/问题撤下、论坛私密权限和真实跨端验收。
- 原始聚合数据见 [`performance-run-2026-11-26.json`](performance-run-2026-11-26.json)；只保存指标，不保存响应正文。

## 本轮验证

环境从项目根目录 `. .\enter-community-env.ps1` 载入。

```powershell
Set-Location .\community-web
uv run --locked pytest -q
uv run --locked pytest ops/test_performance_smoke.py -q
```

结果：网站既有测试 30 passed，1 条既有 Starlette/httpx 弃用警告；L14 压测工具测试 11 passed。压测正式数据和完整统计已保存为同目录 JSON。
