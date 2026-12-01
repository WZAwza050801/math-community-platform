# L55 问题总体状态与证据权限

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22.23.2；隔离合成数据库，不访问正式研究库。

## 修改

- 修复问题列表取导入时 `overall_status`、详情却按当前公开事件计算，导致核验或撤回之后两个接口不一致。列表与详情统一调用总体状态计算，并为列表增加 `overallStatusLabel`，便于现有 Flutter 列表直接显示。
- 新增作者声明默认 `submitted`，不再自动标记已接纳；作者声明或形式化记录不能通过勾选转换成总体核验。更正或撤回已有总体核验时，强制核验人的专门权限、原题总体范围和正确事件类型，不能用普通编辑提交的非总体事件使核验失效。撤回必须引用同题公开事件。
- 录入必须包含适用命题、有效范围及与精度一致的真实日历日期；网页失败时保留完整输入和请求标识，并设置私有禁止缓存。历史事件和来源仍保留；既有总体状态算法没有引入未经核实的结论。
- 修改 `community-web/site_app/read_api.py`、`site_app/writes.py`、`site_app/templates/staff_problem.html`、`tests/test_governance.py`、`tests/test_html_flow.py`、`community-mobile/contracts/README.md` 和本记录；同步根车道与进度表。

## 验收

- 在根目录 `. .\enter-community-env.ps1`，网站 `uv run --locked pytest -q`：**60 passed**，一条既有 Starlette 弃用提示。新增回归先复现作者声明被标为已接纳、列表/详情不一致、非法日期被接受及编辑输入丢失；现覆盖作者声明、核验和撤回前后列表/详情一致、普通编辑越权更正拒绝、错误范围/日期/命题、撤回缺引用、原事件历史保留和 HTML 错误输入转义。
- 小程序 `node --test`：**89 passed、1 skipped**。`node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，问题 Q-A 在共用读取与写作路径仍为待核验；该脚本不模拟真实数学核验。Flutter 及 Android 本轮源码未修改，沿用 L54 的 Flutter 56 passed、Android debug 构建回执。
- 在隔离 Chromium 与独立临时网站中，用合成账号实际执行：无效日期被拒且表单保留 → 作者声明显示待核验 → 总体核验后列表与详情一致 → 撤回该核验后列表和详情恢复待核验，时间线仍保留原事件。临时浏览器与 8994 站点已关闭；仅已有 favicon 404。用户 8000 演示服务未重启，需在合适时机重启后加载新版后端。

## 限制与同步

总体结论模型仍是本地演示：冲突证据的争议状态、可追溯的独立依据模型、真实论坛双向链接和领域核验流程尚未完整接入；不把本机测试视为真实数学结果。微信 GUI/真机、Android 真机、Mac/iOS 和正式内容分别待验。上述项目文件逐项哈希核对后同步独立 `community-local-baseline`，提交号见车道；未推送或修改服务器检出及正式研究库。
