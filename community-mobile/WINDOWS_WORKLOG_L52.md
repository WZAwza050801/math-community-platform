# L52 网页举报回执与公开权限

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22.23.2；仅使用隔离合成 SQLite 和演示账号。

## 修改

- 网页举报成功后进入本人回执，显示受理编号及返回原楼入口，并说明受理不代表举报成立、举报不会自动改变风评。回执和错误页面禁止缓存；回执按当前举报人身份查询，其他账号无法读取。
- 同一请求标识和相同内容重复提交会返回同一张回执。表单验证失败时保留原说明和请求标识；若同一标识已用于不同内容，则不自动再提交，可先查看原回执，避免误发重复举报。
- 修复后端举报目标只核对楼层和主题可见性、漏查主题发布状态及专题可见性的问题。现在只接受公开专题中已发布、公开主题的已发布楼层；该规则同时适用于网页、小程序和 App 共用的接口。
- 修改 `community-web/site_app/writes.py`、新增 `templates/report_receipt.html` 和 `templates/report_error.html`，修改 `tests/test_html_flow.py`、`tests/test_governance.py` 及本记录；根车道和进度总表同步更新。

## 验收

- 根目录 `. .\enter-community-env.ps1`，网站目录 `uv run --locked pytest -q`：**53 passed**，一条既有 Starlette 弃用提示。随后补充已撤下楼层断言，单独执行 `uv run --locked pytest -q tests/test_governance.py -k report_rejects_nonpublic`：**1 passed**。新增回归在旧实现上失败，覆盖重复请求、变更内容冲突、错误输入保留和转义、退出/换号读取、私有缓存，以及撤下主题/楼层和隐藏主题/专题的举报拒绝。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同一隔离库中的网站、小程序和 Flutter 读写链仍通过，Q-A 保持待核验。本轮未改移动端代码；其全量测试、WXML 检查和 Android debug 构建沿用 L51 回执。
- 隔离 Chromium 实际在 102#2 提交合成举报，看到受理提示并刷新回执，通过链接返回原楼；切换到另一合成账号后同一回执返回 404，响应为 `private, no-store`。独立浏览器与网站已关闭；原本机演示服务保留，完整新回执逻辑需在用户方便时重启网站进程后生效。

## 限制与同步

回执只确认受理，不展示举报是否成立；正式论坛、站务辖区权限、发帖限制及真实微信平台仍待接入或验收。上述项目文件逐项核对后同步至独立 `community-local-baseline`，提交号见 L52 车道；原工程、快照和服务器检出不自动同步，未推送或修改服务器与正式研究库。
