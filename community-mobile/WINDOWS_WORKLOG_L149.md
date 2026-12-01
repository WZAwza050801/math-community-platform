# L149：主题类型共用接口（2026-11-28）

## 修改

- `community-web/site_app/db.py` 在主题表增加可空 `topic_kind`，旧数据库按需增加字段，历史主题保留 null，不从标题、来源或关联问题推测类型；升级可重复执行。
- `community-web/site_app/writes.py` 的发表接口接受可选 `topicKind`：`discussion`、`proof_attempt`、`new_question`，省略或 null 表示未标注，其他值拒绝。请求标识仍绑定完整请求，包括类型；仅本人能在待审时通过“我的发表”读取。`site_app/read_api.py` 在公开主题摘要及详情返回类型，原有可见性规则不变。
- 新类型只表示作者选择，不自动创建档案、关联问题或改变问题核验状态。三端页面尚未提供类型选择或展示，见 `contracts/README.md` 的兼容与重试约定。
- 新增 `community-web/tests/test_topic_kind.py`：三种类型经待审、同请求重试、类型冲突、审核公开后的个人与公开读取；验证非法值、无类型旧客户端和旧表重复迁移。数据均为合成数据。

## 测试和限制

- Windows，根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：223 passed、1 条 Starlette 依赖弃用警告；新增专项 5 passed。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离数据库 `ok: true`，问题依据撤回后恢复待核。此次现有联验仍使用未标注类型，分类的跨端实际提交与界面验收待接入后再测。
- 本轮未改小程序或 Flutter 页面；沿用 L147 小程序 360 passed/1 opt-in skipped，L146 Flutter 257 passed、analyze 和 Android debug 构建。8999 旧进程未重启；微信本轮未编译，实体机和 iOS 待验。

## 后续与同步

- 按共用契约在网站、小程序、Flutter 实现类型选择、草稿和显示；对旧版待确认请求必须保持原请求体，避免错误的幂等冲突。需要单独验证审核、撤下、服务切换和各端一致性。
- 原工程、独立本地 Git 快照及服务器检出不自动同步。本轮代码与记录需核对后同步本地快照，不推送或部署；快照号见根目录车道登记。
