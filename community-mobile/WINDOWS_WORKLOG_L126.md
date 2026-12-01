# L126 本人赞同状态

2026-11-27，Windows；Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0；只使用隔离 SQLite 和合成账号。未上传、发布或修改服务器及正式研究库。

## 修改

- `community-web/site_app/writes.py` 增加 `GET /api/v1/me/discussions/{topicId}/likes`：必须登录，仅返回本人对该公开讨论中当前公开楼层的赞同编号；隐藏讨论 404，模拟论坛不可核查 503，成功和错误均 `private, no-store`。公开讨论 API 不返回本人状态。网页 `main.py` 和讨论模板只在当前会话页面展示本人状态，页面禁止缓存。
- 小程序讨论页用独立的本人接口异步读取，旧服务无接口、回执缺失或无效、网络故障时显示状态暂不可用，绝不推断为未赞同；换账号/服务、离页、刷新或赞同操作后的旧请求不能覆盖当前状态。成功操作后重新读取当前账号状态。`test/discussion_likes.test.js` 覆盖隐私和乱序等情况。
- Flutter `community_api.dart` 和 `read_path.dart` 对目标楼层读取同一接口；与当前账号、令牌、服务和页面一致时才显示本人状态。读取错误显示暂不可用；结果反映最近一次读取，其他设备操作后需重读。`app/test/discussion_likes_test.dart` 覆盖当前账号、换号和缺失状态。
- 网站、小程序和 App README、Mac 交接与共用契约更新；`scripts/joint_acceptance.mjs` 和 Flutter 联验检查小程序赞同、网页本人状态、Flutter 读取并取消、网页和小程序重读。

## 已观察结果

- `community-web`：`uv run --locked pytest -q` 211 passed，1 条已有依赖弃用提示；新增私有接口和网页状态测试先失败，修复后通过。覆盖跨账号、未登录、隐藏与撤下、论坛不可用和禁止缓存。
- 小程序目录 `node --test test/*.test.js`：303 passed、1 skipped；根目录 `community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- `node community-mobile/scripts/joint_acceptance.mjs` 在独立合成站返回 `ok: true`；两项 Flutter 联验通过，同一合成账号的本人状态与总数在网站、小程序模型和 Flutter 读取一致，问题 Q-A 的特例不改变原题总体待核验状态。
- 首次 Flutter 全量测试有 4 项失败：三个既有测试文件中的网络替身对未列出的新私有接口统一返回 401，导致会话在原测试预期之前失效。补充该新接口的合法合成响应，保留原有通过 `/api/v1/me` 触发失效的测试；四个相关测试文件复跑 14 passed，最终全量回归见下一条。
- 修正替身后，`flutter test --no-pub --concurrency=1 --reporter expanded` 为 201 passed、2 项联验跳过并由联合验收另跑；`flutter analyze --no-pub` 无问题。
- 依次执行 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8998` 和 8000 版本，均成功。当前 `app-demo-8998-debug.apk` SHA-256 `F734BC3112B47E6CAC6538EB86402D0C7EDF9CC2AF8269600813B8B2D8C1CC45`；`app-debug.apk` SHA-256 `CB00B606C3B6D118B60A3062E55B7E26C2C5B467A9ADCC4556E334D22C5599E4`。旧包备份于系统临时目录；两包仅供 Android 模拟器，本轮未在设备安装新版。实体 Android、iOS 和微信真机均未验。
- 微信开发者工具游客工程临时连接仅监听 `127.0.0.1:18966` 的隔离站，通过 CDP 调用实际小程序页面方法：本人状态从未赞同、总数 0 变为已赞同、1，再取消为未赞同、0。该操作不是人工点击或真机验收。第一次指针脚本因未观察到预期状态而停止，服务器没有收到赞同请求；一次临时状态检查后页面栈未及时回到新闻，下一次脚本按前置条件拒绝运行。确认没有其他会话或草稿后重新编译恢复首页，再通过页面方法完成验收；随后清理本轮合成会话、恢复 8998、重新编译回新闻首页，确认仅保留原 `community.devPort` 缓存。临时站已关闭且 18966 不再监听。
- 自动审批拒绝删除本轮隔离数据库，未提供更具体原因。文件保留在 `%TEMP%\math-community-l126-d54710713ccf4004982c2313ed88e89f.sqlite`，仅含本轮合成数据及测试会话；没有尝试绕过拒绝。此文件不进 Git 或服务器。

## 后续与边界

原 8000 和 8998 演示进程没有重启，后端尚未加载新接口；登录移动端可能显示“赞同状态暂不可用”，须在方便时重启演示服务并刷新。已有页面和其他设备的状态是读取时快照，需重新读取。正式微信身份、真实论坛权限及实时同步、微信/Android 实体设备、Mac/iOS 和正式部署仍待条件。

原工作目录和 `community-local-baseline` 独立；本轮项目文件需逐项同步本地快照。构建产物、根目录车道/进度表和临时数据库不纳入快照，服务器检出不会自动同步，不推送。
