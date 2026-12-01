# L150：网站选择和显示主题类型（2026-11-28）

## 修改

- `community-web/site_app/templates/compose.html` 可选普通讨论、证明尝试、新问题或暂不标注；`site_app/writes.py` 的表单提交保持旧版不带类型请求兼容，验证失败时保留选择、标题和问题编号。
- 专题列表、本人发表和公开讨论通过 `site_app/templates/topic_kind.html` 显示已标注类型，未标注的旧主题不推断类型；未知值显示“类型未识别”。类型本身不创建档案、不改变核验状态。
- 发现当前 8999 的 Jinja 模板自动更新，但旧后台不支持保存类型。新表单须由后台明确提供 `topicKindSupported` 才显示选择；旧进程加载新模板时显示提示，要求保存内容后重启并检查已有问题编号，避免静默丢弃用户选择。
- `community-web/tests/test_topic_kind.py` 验证表单错误保留、待审本人查看、审核后公开详情和专题列表，以及模拟旧进程隐藏选择。

## 测试和限制

- Windows，根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：225 passed、1 条 Starlette 依赖弃用警告；类型和表单专项 10 passed。
- 当前 `http://127.0.0.1:8999/communities/number-theory/compose` 的匿名 HTTP 响应为 200，未含类型选择框，包含旧服务提示；未重启或更改现有演示数据库。该检查只验证服务器响应，不代表浏览器视觉验收。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离合成数据库 `ok: true`。旧联验未提交带类型的新主题，微信和 Flutter 类型选择、展示及跨端分类一致性尚需实现和验收。
- 本轮未改微信或 Flutter 代码；沿用 L147 小程序 360 passed/1 skipped、L146 Flutter 257 passed 与 Android debug 构建。实体机、iOS 和微信编译待对应条件或后续验收。

## 后续与同步

- 微信和 Flutter 接入前需要可核验的服务端能力标记，避免较旧服务端忽略未知字段；同时保留旧版待确认请求原样重试。需要用隔离站实际验证三端同一类型和撤下场景。
- 原工程、独立本地 Git 快照和服务器检出不自动同步。本轮文件核对后同步本地快照，不推送或部署；快照号见根目录车道登记。
