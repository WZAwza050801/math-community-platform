# L157：待审首楼一致性保护（2026-11-28）

## 发现与修改

- 复现：在隔离合成库将待审主题首楼标为撤下后，旧审核接口仍返回成功并把主题改为公开，但首楼没有公开；审核页虽提示正文不可用，仍显示通过和退回按钮。仅由隔离测试模拟数据异常，不代表正常发表路径会主动撤下待审首楼。
- `community-web/site_app/writes.py` 在已有 `BEGIN IMMEDIATE` 审核事务中重新核对首楼存在、处于待审、作者与主题一致且正文非空；不满足时返回 409，不改变主题、楼层、通知或幂等回执。发布首楼行数也需为一，否则整个事务回滚。已成功审核的同一请求仍先按原幂等回执重放。
- `community-web/site_app/templates/staff.html` 在正文不可用时隐藏附件及审核按钮并提示核对数据；后台查询与审核采用同样的首楼条件。旧进程如果先加载新模板，缺少本轮能力标记时隐藏审核入口并提示重启。异常数据保留待审，当前无自动修复入口，需维护人员核对后处理。
- 修改 `community-web/site_app/writes.py`、`site_app/templates/staff.html`、`tests/test_topic_kind.py`、`community-web/README.md`；同步本验收记录、`community-mobile/ACCEPTANCE.md`、`acceptance/L157/unavailable-opening.png` 及根目录车道和进度表。

## 验证

- Windows；项目根目录 `. .\enter-community-env.ps1`，网站目录 `uv run --locked pytest -q`：**234 passed、1 条既有 Starlette 弃用警告**。首楼缺失、撤下、作者不一致、空白及旧进程能力标记专项 6 passed；并发审核、附件及类型专项在最终全量测试中通过。先以测试复现旧代码错误，再修复。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验分别通过；同一合成账号、问题 Q-A、讨论 102#3 等跨端对象一致，特例并未自动解决原题。此为隔离接口联验，不代表真实设备同时登录。
- 独立 Chrome、127.0.0.1:18957 临时合成站与单独 SQLite：创建待审主题 117，直接在该隔离库模拟首楼撤下。站务页面显示“待审正文不可用”且该主题没有审核按钮；截图在 `acceptance/L157/unavailable-opening.png`。合成站务直接调用审核接口返回 409，公开读取返回 404。浏览器未观察到页面脚本异常，既有 favicon 请求返回 404。附件授权沿用 L156 的自动化测试，本轮没有进行附件真机验收。
- 隔离浏览器、临时服务和数据库已关闭并清理。8996、8999 原有演示继续运行，但 Python 进程尚未加载本轮修改；保存用户工作后重启才会使用新版保护，旧进程读到模板会提示重启。

## 交接

本轮只改网站，Android 包及小程序不变，最近的 Android 构建及微信实测见 L155。真实论坛、真实平台凭据、移动设备、Mac/iOS 和正式部署仍需各自条件。原工程、独立本地 Git 快照和服务器检出不会自动同步；本轮文件单独核对并同步本地快照，提交号见根目录车道；未推送、公开发布或更改服务器研究库。
