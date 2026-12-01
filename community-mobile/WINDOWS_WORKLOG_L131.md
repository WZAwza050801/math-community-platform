# L131 小程序专题阅读修复

2026-11-27，Windows，Node 22.23.2、Python 3.12 / uv、微信开发者工具 Nightly 2.01.2601082 游客模式；仅连接 8999 本机合成演示。未上传、发布或修改服务器及正式研究库。

## 发现和修改

- 原 `miniprogram/pages/community/detail.js` 对除空专题外的所有专题固定显示“数论”，没有读取专题、置顶或讨论列表；空专题也没有发表入口。这不满足从专题浏览讨论的核心流程。
- `pages/community/detail.{js,wxml}` 读取 `/api/v1/communities/{slug}`，显示专题名称、说明、置顶及公开讨论，点击进入相应讨论首楼；支持加载更多、去重和失效游标处理。空专题保留发表入口；论坛不可用、专题不存在或返回格式不符时显示错误而非虚假空列表。
- `pages/community/index.js` 和详情页在返回时重新读取；页面隐藏后旧请求不能覆盖新结果，服务地址变化时清空旧专题并阻止旧点击。专题撤下、分页 403/404/503、分页快照失效均清除不可再确认的详情。离线样例按所选专题匹配，缺失编号不再默认跳到数论。
- 新增 `test/community_detail.test.js`、`test/community_index.test.js`，更新小程序 README 和 `ACCEPTANCE.md` 的当前演示入口。

## 验证

- 根目录 `. .\enter-community-env.ps1`；小程序目录 `node --test test/*.test.js`：**316 passed、1 skipped**（可选实时用例）；专题专项 13 passed。先编写专项时因旧页面没有页面生命周期而失败，修改后通过。
- 根目录 `community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。`node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999` 实际点击编译并观察运行进程替换、新闻加载；采集到 3 条微信 `SdkReport` 的 `net::ERR_CONNECTION_CLOSED`，可能重复或回放，Node 退出 2，不把这轮记成日志全绿。
- 微信开发者工具：在无社区账号及草稿缓存的游客状态下，通过调用页面方法从专题目录打开 8999 的数论专题，数据及渲染文字包含置顶讨论 101、讨论 102 和发表入口；进入讨论 102 首楼成功。重新编译后打开空专题，页面及渲染文字显示“空专题”“还没有公开主题”和发表入口；返回目录再打开数论成功。当前开发工具留在数论专题。以上是实际开发工具运行，但并非逐项人工点击或真机验收。
- 从讨论页程序调用返回时曾等待 40 秒未确认，第二次调用返回 `success` 时页面栈仍停在讨论；原因未确认。另一次自写编译等待器在重载期间因临时没有 appservice 而提前退出，稍后已观察到首页恢复，并以现有受保护编译脚本重新验证。不得将这些现象直接归咎于业务页面或当作已解决；微信完整人工路径与真机仍待核对。
- 网站和 Flutter 业务代码未变，本轮未重跑其全量测试或 Android 构建；最近网站 216 passed、跨端联验见 L127，Flutter 201 passed / 2 联验另跑见 L126，Android 8999 包及模拟器走查见 L128/L130。

## 交接

本次专题源码、测试、README、验收入口和本记录同步至独立 `community-local-baseline` 并本地提交；提交号见根目录车道和进度表。核对 Flutter `CommunityPage` 发现目前只读取首批讨论，没有使用 `nextCursor`，返回页面也没有自动重读；这是可在 Windows 继续完善的跨端缺口。原工程与 Git 快照、服务器检出不会自动同步。正式微信 AppID、实体设备、真实论坛/邮件、Mac/iOS 和正式部署仍待各自条件。
