# L82 小程序公开个人页

日期：2026-11-27；Windows、Node 22.23.2，合成账号、隔离端口和临时 SQLite。

## 修改

- `miniprogram/app.json`、`pages/user/index.{js,json,wxml}`：增加公开个人页，显示昵称、简介、研究方向、公开等级和公开主题，主题进入对应讨论首楼；仅取公开接口字段，过滤无效或明确标记为非公开的主题，不在客户端保存邮件、具体扣分或其他非公开字段。返回页面或切换服务时重新读取，失效和网络错误提供提示；无返回栈可回新闻。
- `pages/discussion/detail.{js,wxml}`：公开楼层的作者可打开个人页；仅处理当前可见楼层，离开页面后拒绝旧点击。
- `pages/me/index.{js,wxml}`：当前登录用户可查看自己的公开资料。
- `test/public_profile.test.js`：7 项逻辑测试覆盖公开字段、导航、无效链接、迟到响应、数据来源变化及离线提示；`test/participate.test.js` 增加隔离网站验证，`miniprogram/README.md` 更新操作说明。

## 实际验收

在根目录 `. .\enter-community-env.ps1` 后：

- 小程序目录 `node --test`：184 passed、1 skipped。隔离站测试创建一篇待审主题和一篇审核通过主题，游客只能在公开个人页看到后者；随后只修改该测试临时 SQLite 中的已公开主题状态以模拟撤下，返回页面后该主题消失。此操作验证读取和重查，不代表已实现网站的主题撤下管理流程。
- `community-mobile\scripts\wechat-local-check.ps1`：17 个 WXML、2 个 WXSS、27 个 JavaScript，错误 0；此结果不等于微信 IDE 完整工程编译。
- `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离服务 `ok: true`，同一合成账号、102#3、Q-A 和来源一致。
- Flutter 源码未变；Flutter 全量测试和 Android debug 构建沿用 L79。

## 限制与交接

离线演示夹具没有公开个人资料，页面会明确提示连接网站；不会把演示账号邮箱等测试身份当成公开资料。微信开发者工具完整编译、个人页视觉、真机返回和无障碍尚未实测；真实论坛的公开权限需另行接入验证。独立本地 Git 快照按车道逐项同步核验，提交记录见 `SESSION_LANES.md`；原工程和服务器不自动同步，未推送或发布。
