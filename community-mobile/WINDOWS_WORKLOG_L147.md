# L147：网站与微信通用主题发表入口（2026-11-28）

## 修改

- W18/M10 已有通用主题发表接口，但网站与微信入口称“发表证明”，容易误导提出新问题的用户。本轮把网站 `site_app/templates/{compose,community,account,register,verify}.html` 和微信 `pages/{community/detail.wxml,composer/index.js,composer/index.wxml,me/index.wxml}` 中对应文案改为“发表主题”，说明新问题、证明和讨论均可先发表，关联已有问题编号可留空。未修改接口或草稿存储结构。
- `community-web/tests/test_html_flow.py` 加入隔离合成账号通过网站表单提出新问题：确认待审主题已建立、没有问题关联，也没有凭空创建问题档案。既有发表证明和引用测试继续通过。

## 环境与结果

- Windows，根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：217 passed，1 条 Starlette 依赖弃用警告；小程序 `node --test test/*.test.js`：360 passed、1 项 opt-in 跳过；根目录 `.\community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。
- 当前 8999 合成演示网站匿名 GET `/communities/number-theory` 返回 200，内容包含“在这个专题发表主题”；网站表单提交在隔离测试数据库验收，没有改写现有演示数据。尝试启动隔离 Chrome 保存页面截图被系统自动审批以“blocked by policy”拒绝，因此本轮未取得网页浏览器截图。
- WaterTian 状态确认当前仍连接原项目、游客 AppID、内置 CLI 和开发工具服务端口，官方 MCP 未检测到；`node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999` 在预检阶段发现页面栈含讨论详情，按保护规则退出 1，未重载或实际编译。现有工具页面和用户可能的输入未主动改动，本轮微信图形界面与该改动的实际编译尚未验证。之前 L145 已实测的统计请求连接关闭问题仍需跟踪。

## 后续与同步

- 发表新问题不会自动编入问题档案；已编目问题的原讨论可由编辑手动关联。当前尚未保存“普通讨论 / 证明尝试 / 新问题”的独立类型字段，需继续实现和验收后才能算完整 W18；真实 AppID、微信真机、Android 实体机和 iOS 各待对应条件。
- 本轮未改 Flutter，257 passed、analyze、Android 包及联合验收沿用 L146；原工程与独立本地快照及服务器检出不会自动同步。代码与记录需核对后同步本地快照，不发布或推送。
