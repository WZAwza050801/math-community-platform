# L85 讨论可见性统一

日期：2026-11-27；Windows、Python 3.12、Node 22；使用合成数据与隔离临时 SQLite，没有操作真实论坛或正式研究库。

## 修改

- `community-web/site_app/writes.py`：公开资料、关注动态、引用页和新闻关联重新核对讨论及其所属专题的公开状态；本人记录保留自己的内容，对不可见讨论隐藏标题，并修正公开状态。公开资料及引用页禁止缓存，私人动态采用 private、no-store。
- `community-web/site_app/read_api.py`：新闻和问题关联不再指向撤下的楼层；移除档案投影后残留的结构化问题关联不再对外返回。不自动改写作者填写的正文。
- `community-web/tests/test_visibility_closure.py` 和 `test_withdrawn_associations.py`：用临时数据库覆盖隐藏专题、主题、楼层及失效关联；`community-web/README.md` 记录行为及边界。

## 验收

在项目根目录执行 `. .\enter-community-env.ps1`：

- `community-web` 下 `uv run --locked pytest -q`：118 passed，1 条既有 Starlette 弃用警告。
- `community-mobile/miniprogram` 下 `node --test`：194 passed，1 skipped。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验通过。通用联验不覆盖实际论坛的专题转私有操作。
- 独立浏览器连接临时网站：先看见公开主题，再仅修改临时数据库将专题设为私密；公开个人页不再列出该主题，其他公开主题仍在，直达原引用页返回 404 且不显示楼层摘录。控制台另有既有 favicon 404。此处模拟状态变化，不代表完成真实论坛的撤下管理。
- Flutter 源码未变，Flutter 全量测试和 Android debug 构建沿用 L83；本轮未重复构建。
- 随后重新运行 `community-mobile/scripts/wechat-local-check.ps1`：17 个 WXML、2 个 WXSS、27 个 JavaScript，错误 0；这不是微信 IDE 完整编译。

## 限制与交接

真实论坛权限事件同步、跨服务缓存、微信开发者工具 GUI、真机和 iOS 尚待验收。此会话可直接调用已配置的 WaterTian 微信 MCP；状态检查识别本机 CLI 和项目，但官方内置 MCP 当前未检测到。微信工具当前打开其他项目，未切换或重启。`jiawei686/wechat-dev-mcp` 尚无安装配置记录，也未做小游戏验收。

本任务代码、测试、README 和本记录需要逐项同步到独立本地 Git 快照并校验；最终提交号见根目录 `SESSION_LANES.md`。原目录、独立快照和服务器检出互不自动同步，没有推送或发布。
