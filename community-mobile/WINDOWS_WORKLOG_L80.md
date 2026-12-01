# L80 小程序本人信息弱网状态

日期：2026-11-27；Windows，Node 22.23.2；使用合成账号、请求失败模拟和隔离临时数据库。未切换现有微信开发者工具项目。

## 修改

- `miniprogram/pages/me/index.js`：分别记录发表、风评、通知、资料的读取状态，部分请求失败时不再把失败伪装成空记录；页面内资料按字段保护编辑，刷新和保存期间继续输入不会被旧响应覆盖，换账号清除上一账号未保存输入；会话缺失登录凭据时显示访客状态。
- `miniprogram/pages/me/index.wxml`：分别显示加载、读取失败及点击重试、真实空记录；资料加载失败时保留已输入内容并提供重试。
- `miniprogram/test/me_weak_network.test.js`：6 项逻辑测试覆盖部分失败、恢复、资料丢失复现、保存中继续输入、换号隔离及无凭据会话；`miniprogram/README.md` 记录能力及限制。

## 实际验收

在根目录执行 `. .\enter-community-env.ps1`：

- 小程序目录 `node --test`：168 passed、1 skipped；新增用例在修改前复现资料被清空、部分请求失败缺乏独立状态、无凭据会话误显已登录。
- 根目录 `community-mobile\scripts\wechat-local-check.ps1`：16 个 WXML、2 个 WXSS、26 个 JavaScript，错误 0；这是本机编译器检查，不等于微信完整工程编译。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 跨端用例通过，隔离服务 `ok: true`，同一合成账号、Q-A、102#3 与来源一致。
- Flutter 源码未变；Flutter 全量测试和 Android debug 构建沿用 L79 的记录。

## 限制与交接

输入保护只覆盖当前页面仍在内存中的编辑；销毁页面、重启或设备损坏后不能保证资料输入恢复。请求仍依次读取，真实弱网耗时、读屏、微信基础库兼容和小程序 IDE 的显示与交互均需实测；M17 因缺少真机等条件仍未完成。个人信息测试只用合成账号。独立 `community-local-baseline` 按车道逐项同步并核验，提交记录见根目录 `SESSION_LANES.md`；原工程与服务器不会自动同步，未推送或发布。
