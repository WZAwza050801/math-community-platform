# L102 已编目问题关联公开讨论

日期：2026-11-27。Windows、Python 3.12、Node 22、Flutter 3.50.1；仅使用合成账号、隔离 SQLite 和独立浏览器，未访问正式研究库。

## 修改

- `community-web/site_app/db.py` 和 `writes.py`：档案编辑可在问题编辑页选择已有公开讨论及楼层，关联到已存在的规范问题编号。服务端校验编辑身份、问题与当前公开状态；浏览器表单校验会话 CSRF，API 要求 Bearer 授权。关联和包含编辑者、时间的审计记录同一事务写入，重复关联不重复写，已有同主题其他楼层时返回冲突并保留原关联。关联不生成证据，也不改变总体状态。
- `site_app/read_api.py`：被关联楼层撤下后，问题与讨论两侧均不显示该关联；公开恢复后原记录仍在。`site_app/templates/staff_problem.html` 展示关联、输入和状态说明；提交证据后关联入口仍保留。
- `community-web/tests/test_archive_discussion_links.py`：覆盖身份、CSRF、参数、重复和不同楼层冲突、专题/主题/楼层隐藏、审计失败事务回滚、批次切换和回退、编辑表单与问题状态不变。
- `miniprogram/utils/read_model.js` 和问题详情页面：问题有多个公开关联时列出其他楼层，并保留从原楼进入时的返回入口；不接受隐藏页面或不在当前列表中的旧点击。`test/discussion_problem_navigation.test.js` 覆盖多个关联和返回路径。
- `scripts/joint_acceptance.mjs`、`app/test/joint_acceptance_test.dart`：在同一隔离站创建新的关联，核对网站、小程序读模型和 Flutter 读取到相同的 101#1 与既有 102#3，问题仍为待核验。

## 实际验收

根目录 `. .\enter-community-env.ps1`：

- `community-web` 运行 `uv run --locked pytest -q`：149 passed，1 条既有依赖弃用警告；新增链接专项最初因功能缺失失败，完成后通过。审计写入故障时实际注入数据库错误，验证关联被回滚。
- 小程序 `node --test --test-reporter=spec`：248 passed、1 opt-in skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、29 JavaScript，错误 0。不是微信 IDE 整工程编译。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验通过，三端同读 101#1、102#3 与 Q-A，Q-A 保持 `pending_verification`；`flutter analyze --no-pub` 无问题。本轮未修改 Flutter 应用代码，完整 Flutter 177 passed/2 skipped 及 Android debug 构建沿用 L101。
- 独立 Chrome 临时会话及 18997 临时服务：以合成档案编辑登录，关联 Q-A 与 101#1，页面显示成功及原有 102#3；公开档案点击 101#1 到达对应楼层，状态仍待核验。控制台只有既有 `/favicon.ico` 404；测试后关闭本轮浏览器和服务，未切换用户微信工具项目。

## 限制和交接

这是人工关联已有公开编号与已有公开楼层，不等于自动编目、证据核验或对数学结论作判断；不同楼层冲突需要人工处理，目前没有编辑或撤销关联的专门流程。档案批次中缺少该问题时链接不会公开展示，保留记录供问题回归后恢复；真实论坛权限同步、真实来源、正式编目与跨服务缓存尚待验收。微信开发者工具 GUI、真机和 Mac/iOS 未在本轮验证；旧网站服务需重启才能加载本轮代码及新表。

本轮项目文件需逐项同步至独立本地 Git 快照，提交号见 `SESSION_LANES.md`。原工作目录、快照与服务器检出不会自动同步；未推送、上传或发布。
