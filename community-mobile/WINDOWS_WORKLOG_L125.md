# L125 讨论赞同与取消

2026-11-27，Windows，Python 3.12.13 / uv 和 `uv.lock`、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0；仅隔离 SQLite 与合成账号。没有上传、发布、修改服务器或正式研究库。

## 修改

- `community-web/site_app/writes.py`：赞同和取消都重新核查专题、讨论和楼层是否公开；未知、隐藏、撤下及超范围楼层不能操作。接口的 `desired` 必须为布尔值，省略时兼容旧赞同行为；同账号重复相同操作不增加计数。Bearer 请求使用身份令牌，Cookie 接口和网页表单校验会话 CSRF；接口成功和错误均禁止共享缓存。
- `site_app/main.py`、`templates/discussion.html`：网页显示赞同及取消两个按钮，附会话 CSRF，登录讨论页禁止共享缓存。`tests/test_like_visibility.py` 和 `tests/test_html_flow.py` 覆盖重复、跨账号、隐藏状态、参数、会话切换与 CSRF。
- `community-mobile/miniprogram/pages/discussion/detail.js` / `.wxml`：公开楼层提供两个明确动作；同页请求进行中暂停相反操作，即使页面刷新也要等旧请求结束。换号、换服务或离页后的旧回执不修改当前页面；异常或无效回执提示重试相同动作。`test/discussion_likes.test.js` 覆盖这些边界。
- `community-mobile/app/lib/read_path.dart`：在共用讨论页的同一行提供赞同及取消；同页操作中暂停两个入口，账号、服务或页面改变后的旧回执不更新界面。`test/discussion_likes_test.dart` 和现有 `test/widget_test.dart` 覆盖动作、并发与布局。App 不显示本人是否已经赞同，仅显示公开总数。
- `community-mobile/scripts/joint_acceptance.mjs`、`app/test/joint_acceptance_test.dart`：用同一合成账号在小程序接口赞同，Flutter 重复赞同不累加并取消，网站和小程序数据读取返回的总数；这不等于三端实体 GUI 同时操作。
- 更新网站、小程序、App README、`app/MAC_HANDOFF.md` 和 `contracts/README.md`。不同设备并发相反操作以服务端实际处理顺序为准；真实论坛身份、权限和同步仍未接入。

## 已观察结果

- 新增网站专项先复现 4 项失败：非布尔动作、隐藏专题/讨论仍可赞同、网页无取消和 CSRF。完整网站 `uv run --locked pytest -q` 在最后一处私有错误响应改进及新增测试前为 208 passed、1 条依赖弃用警告；最终 `uv run --locked pytest tests/test_like_visibility.py tests/test_html_flow.py::test_discussion_separates_report_block_logout_and_closure tests/test_governance.py::test_w20_quote_and_like -q` 为 9 passed、同一警告。
- 小程序新增专项覆盖赞同/取消、同页并发、换号/换服务/离页、无效回执、掉线及刷新；其中刷新期间过早允许相反操作先被测试复现并修复。最终小程序完整 `node --test test/*.test.js`：300 passed、1 skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。微信开发者工具实际渲染 102#3 的两个按钮；未在现有演示库中以真实账号点击。
- 最终 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同账号赞同、重复和取消，以及原有问题、来源和证据核对通过，两项 Flutter 跨端测试通过。
- 首次 Flutter 全量回归中新增取消操作占用额外一行，导致原正文链接测试在 600px 视口外点击失败；合并为同一行后专项通过。最初一轮测试过程中修改提示文字已中止；之后全量通过，但 `flutter analyze --no-pub` 提出 5 条异步上下文/代码格式提示。添加显式生命周期检查与括号后 analyze 干净，最终 `flutter test --no-pub --concurrency=1 --reporter expanded`：198 passed、2 项联验跳过并由上述联合验收单独执行。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8998` 和相同命令的 8000 版本均成功。模拟器 8998 APK 226534469 字节，SHA-256 `959AF9983AB80A943897A481B3DAF06113C27A0DC43CF354A20E0073ACAB4F3E`；标准 8000 APK 226545623 字节，SHA-256 `2E61D16A693D142F2FF120BAC645D406E3C753E73134BF78593284F68E35B954`。旧包已备份到系统临时目录，生成包不纳入 Git。
- 只读 Android 35 模拟器 `app01-poc` 安装 8998 APK 成功，从新闻进入 102#3，界面显示同一行赞同与取消；未登录点击取消显示“请先登录”。这一步只读取 8998 演示站，未执行真实用户操作；模拟器已关闭，`adb devices -l` 无实体设备。Android 地址 `10.0.2.2` 不适用于实体手机。

## 环境与交接

用户预览的 8000 和 8998 服务继续运行，8998 后端是本次代码修改之前启动的进程；须在方便时重启后才能加载本轮服务端规则，不能将旧进程当作新代码验收。微信真机、实体 Android、Mac/iOS、真实论坛及正式部署仍需条件。原工程和 `community-local-baseline` 独立，修改须逐项同步本地快照；不自动同步服务器或推送。
