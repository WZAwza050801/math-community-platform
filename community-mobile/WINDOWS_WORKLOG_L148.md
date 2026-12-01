# L148：网站新主题不再预填示例问题（2026-11-28）

## 修改

- 对照 W18 发现 `community-web/site_app/writes.py` 新建主题的 GET 页面虽标注已有问题编号可留空，却默认填入 `Q-A`，用户不改动直接提交时会误关联。现默认留空；用户主动填写、失败返回时的原编号与草稿继续保留。
- `community-web/tests/test_html_flow.py` 从网页实际渲染的输入框取默认值提交合成新问题，确认没有隐含关联、不会自动创建问题档案；另验证已有 Q-A 可明确关联，表单错误时保留 Q-B 和标题。

## 测试与限制

- Windows，根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：218 passed、1 条 Starlette 依赖弃用警告；专项 3 passed。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离数据库 `ok: true`，三端同账号与 102#3 一致；撤回总体证据后 Q-A 保持待核验。此联合验收不覆盖浏览器输入行为，表单专项由隔离 TestClient 验证。
- 未重启正在运行的 8999 演示服务，因此原服务端进程仍可能显示预填的 Q-A；需在合适时保存用户状态并重启该演示进程，才会加载新代码。本轮未在真实浏览器或微信模拟器操作，未连接真实账号。
- 本轮未改小程序与 Flutter；沿用 L147 小程序 360 passed/1 opt-in skipped，以及 L146 Flutter 257 passed、analyze、Android debug 构建，设备及 iOS 待验。

## 同步与下一步

- 原工作目录、`community-local-baseline/` 和服务器检出独立。本轮代码、测试及记录需核对后同步本地快照，不自动推送或部署；快照号见车道登记。
- 新问题的独立类型保存、分类展示及正式编目入口仍需按三端共同规则继续实现；关联或提出问题本身不代表已解决。
