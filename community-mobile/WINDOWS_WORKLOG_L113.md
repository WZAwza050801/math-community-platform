# L113 新闻投稿回执、冲突与重复来源保护

2026-11-27，Windows，项目共享 Node 22.23.2、Python 3.12/uv 和锁定依赖；隔离联验使用临时 SQLite 与合成账号，不写用户的 8000 演示站，不上传发布。

## 修改

- `community-mobile/miniprogram/pages/news/submit.js`、`submit.wxml`：409 冲突保留草稿和冲突状态，不再把原标识的旧回执认成当前正文成功；可主动查询已有编号，并在明确确认后恢复编辑，期间不自动发送。账号、服务、离页和本机存储异常均有保护。字段值未变时不改变已完成的回执状态。
- 网站原有相同来源去重不会接收第二份正文。`community-web/site_app/writes.py`：网站表单现在提示当前正文没有作为新稿送出，并保留输入；本人回执查询增量返回 `duplicate`，仅提供去重标志，不泄露正文，旧数据缺此字段时保留原样。
- 小程序区分新稿成功与来源重复；来源重复时保留正文和新请求标识，等待用户核对。对于不包含去重标志的旧服务回执，保留并要求人工核对，避免把不确定结果当作成功。保存失败时保留原待确认记录；冲突标志无法写入时提醒不要关闭页面。如果用户仍关闭，故障存储无法保证标志持久化，须人工核对。历史待确认草稿也可能没有冲突标志。
- `community-mobile/contracts/README.md`、小程序 README 记录协议和恢复限制；`test/news_submission.test.js`、`test/participate.test.js`、`community-web/tests/test_governance.py` 和 `test_html_flow.py` 补充回归。测试先复现冲突、重复来源和丢回执误报，再修复。

## 验证

- 根目录 `. .\enter-community-env.ps1` 后执行 `node --test community-mobile/miniprogram/test/*.test.js`：271 passed、1 skipped。隔离网站真实接口测试依次复现旧标识冲突、人工查询、恢复、重复来源保留正文，修改来源后另行提交成功；另测换账号、离页、存储故障及缺字段的旧回执。
- 根目录 `.\community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0；这是微信自带编译器和脚本语法检查，并非完整 IDE 界面回执。
- `community-mobile/scripts/joint_acceptance.mjs`：隔离网站、小程序逻辑和 Flutter 两项联验通过，102/3、Q-A、source-01 等对象一致，证据撤回后状态回到待核验。此项不替代微信 GUI 或 Android 真机。
- 网站 `uv run pytest -q`：197 passed、1 条第三方弃用警告。Flutter 源码本轮未修改；完整 Flutter 测试与 Android debug 包以 L111 为准。
- 当前 WaterTian MCP 状态检查成功，已指向原项目，微信开发者工具项目已打开，服务端口开启；模拟器当前首页且无本项目会话缓存。工具仍有更新下载失败弹窗，本轮没有代用户点击，也未将本轮新闻表单称作实际 GUI 验收。已运行的 8000 服务没有重启，查看本轮后端行为需用户方便时重启演示服务；现有演示数据须先自行保留。

## 交接

MCP 并非两个都已安装：WaterTian 0.9.22 已配置；jiawei686 未安装或验证，本项目为小程序而非小游戏。官方内置 MCP 当前状态检查未发现可用实例，微信自带 CLI 和编译器可用；自动化导航与完整编译日志闭环仍不稳定，参见 L108/L109。真实 AppID、微信登录、体验版和真机、Android 实体机及 Mac/iOS 留待相应条件。

原工程与 `community-local-baseline`、服务器检出互不自动同步。本轮涉及的 10 个代码、测试、README 和记录文件已同步到本地快照并逐项进行 SHA-256 核对；本地快照已提交，不推送、不修改服务器。
