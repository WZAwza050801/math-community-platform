# L152：微信阅读主题类型（2026-11-28）

## 修改

- `miniprogram/utils/read_model.js` 将 `discussion`、`proof_attempt` 和 `new_question` 转为中文；null 或缺失不显示标签，未知类型显示“类型未识别”，不从正文推测。
- `pages/community/detail.{js,wxml}` 的置顶、普通列表和分页保留并显示类型；`pages/discussion/detail.{js,wxml}` 显示详情类型，重新读取时先清空；`pages/me/index.{js,wxml}` 在本人的主题和审核状态旁显示类型。公开和私有读取沿用原权限、撤下及来源隔离。
- `test/community_detail.test.js`、`test/read_model.test.js`、`test/participate.test.js` 验证已知、缺失、未知类型，分页、专题撤下、本人待审与公开主题、讨论撤下时不保留旧标签。隔离合成数据库用于个人记录验证。

## 验证与限制

- Windows，根目录 `. .\enter-community-env.ps1`；小程序目录 `node --test test/*.test.js`：368 passed、1 项 opt-in skipped；根目录 `wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过，隔离数据库 `ok: true`；小程序请求体创建的 `proof_attempt` 可由网站与 Flutter API 读取。类型页面的实际模拟器点击与视觉显示未在本轮验证。
- 微信开发者工具游客项目、8999：受保护脚本实际点击编译、运行进程更新并读到两条新闻；脚本非零退出，采集到 4 条微信 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，可能包含重复或历史回放。未断言所有页面或真机无错。
- 本轮未修改网站与 Flutter；网站 226 passed、Flutter 257 passed、analyze 和 Android 构建沿用 L151/L146。当前 8999 网站仍为旧进程，尚无主题类型数据，需在合适时重启以加载新代码；真实微信、Android 设备和 iOS 待对应条件。

## 下一步与同步

- 继续实现 Flutter 类型选择、持久草稿、回执核验和阅读显示，并对三端进行类型页面的实际验收；不能将类型当成问题已解决或自动建档。
- 原工作目录、独立本地 Git 快照和服务器检出不自动同步。本轮文件需核对后同步本地快照，不推送或部署；快照号见根目录车道登记。
