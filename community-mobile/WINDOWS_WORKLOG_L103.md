# L103 档案关联的撤回、恢复和楼层更正

日期：2026-11-27。Windows、Python 3.12、Node 22 和 Flutter 3.50.1；只用合成账号、隔离 SQLite 及独立浏览器，不连接正式研究库。

## 修改

- `community-web/site_app/db.py`：为已有问题与讨论关联增加状态、版本及追加式处理历史。新表不删除原关联；记录操作人、原因、时间、原楼层和新楼层，档案批次切换和回退保留这些记录。
- `site_app/writes.py`、`site_app/templates/staff_problem.html`：档案编辑可填原因撤回或恢复关联；需要更正楼层时先撤回，再指定新的公开楼层恢复。API 使用 Bearer 编辑会话，网页表单使用会话 CSRF；版本不一致拒绝并提示刷新。相同请求标识重试返回先前操作回执及 `replayed`，不覆盖之后的操作；同一标识不同目标返回冲突。撤回的关联不能通过普通新增入口悄悄恢复。
- `site_app/read_api.py`：问题档案和讨论页都隐藏已撤回关联；恢复或更正前重新检查目标是否公开。该操作只改变回链，不更改独立的证据、来源或数学总体结论。
- `community-web/tests/test_archive_link_corrections.py`、`community-mobile/scripts/joint_acceptance.mjs`：覆盖撤回、恢复、更正、历史、权限、CSRF、状态版本、重复提交、同时操作、审计失败回滚、公开状态及批次切换；联合测试检查网站和小程序隐藏及恢复，Flutter 读回恢复后的相同列表。

## 验收

项目根目录 `. .\enter-community-env.ps1` 后：

- `community-web` 下 `uv run --locked pytest -q`：164 passed，1 条既有依赖弃用警告。新增专项最初 7 项因入口缺失失败；另复现超大讨论编号触发 SQLite 溢出并补充校验。两个并发操作只允许一个使用旧版本成功。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；网站与小程序读模型验证关联撤回后隐藏、恢复后重现，Flutter 在同一隔离站读取恢复结果；问题 Q-A 始终保持待核验，既有证据撤回联验也通过。
- 独立 Chrome 和 18998 临时站实测：合成档案编辑填写原因撤回 Q-A 与 102#3 的关联，页面显示撤回及历史；再填原因更正到 102#1，公开档案显示第 1 楼，编辑历史保留从 3 到 1 的变更，数学状态仍待核验。控制台仅有既有 `/favicon.ico` 404，测试后关闭本轮浏览器和服务。
- 本轮未修改移动端代码：小程序 248 passed/1 skipped、Flutter 177 passed/2 联验跳过、Android debug 构建沿用 L102/L101；两项 Flutter 联验本轮分别通过。微信 IDE 和实体设备不在上述结果中。

## 限制与交接

档案编辑手工判断关联和更正原因；这不是对数学陈述或证据真伪的自动裁决。撤回关联不撤下独立来源、新闻正文或其他链接。处理历史在数据库保留，编辑页目前只显示最近 50 条，尚无分页或导出。真实论坛权限同步、跨服务缓存、公开平台、微信 GUI、真机与 Mac/iOS 仍需分别验收。已有演示网站进程不会自动加载新代码和新表。

本轮项目文件需逐项同步到独立本地 Git 快照，提交号见 `SESSION_LANES.md`；原工程、快照与服务器检出不自动同步，未推送或发布。
