# L88 Flutter 会话失效与草稿恢复

日期：2026-11-27；Windows、Flutter 3.50.1 / Dart 3.14.0；全部使用合成账号和隔离网站，未修改服务器或真实数据。

## 问题与修改

- 旧实现中，已登录请求收到 401 后仍保留内存会话，账号页可能继续显示私人列表。以隔离检出 `6cc50f2` 加载本地快照 `9a4029c` 的原 API 与页面代码，再运行新增测试：当前会话清除和私人内容隐藏两项在修复前失败。
- `app/lib/community_api.dart`：当前会话的认证请求收到 401 时清除令牌及用户并通知页面；操作序号和令牌共同防止旧请求清除新会话，并发 401 只触发一次。现有注销接口对密码错误也返回 401，因此该接口的 401 不推断会话失效；登录失败同样不清除原会话。
- `app/lib/read_path.dart`：收到失效通知时清除本人列表和私人输入，锁定证明、修订和讨论回复；现有草稿按原账号和服务保留，原账号重登后恢复。退出或注销账号的其他行为不变。
- `app/test/session_expiry_test.dart`：覆盖当前及并发失效、换号后的旧 401、同令牌但不同登录代次、密码错误、证明/修订/回复锁定恢复；`app/test/live_api_test.dart` 使用隔离网站确认真实 401 和注销密码错误的区别。`app/README.md`、`app/MAC_HANDOFF.md` 更新交接。

## 验收

根目录 `. .\enter-community-env.ps1`：

- `community-mobile/app` 下 `flutter analyze --no-pub` 无问题；`flutter test --no-pub --concurrency=1 --reporter expanded`：133 passed，2 项联合验收跳过。随后扩充同一专项测试中的修订草稿断言，单独重跑 `flutter test test/session_expiry_test.dart --no-pub --reporter expanded`：7 passed。专项 UI 测试使用模拟响应；隔离站用例另外检查真实服务端撤销及错误密码。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验分别通过。联合脚本验证账号与阅读、投稿和证据一致性，失效及草稿行为由专项测试覆盖。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 为 226,490,615 字节，SHA-256 `55C0B8E4A4465D48DA347FAD939BCF8774C38B2DEE38ADFE4ED2C769154EFC21`。`adb devices` 未列出设备，包未安装；此地址仅供 Android 模拟器连接宿主机。

## 限制与交接

当前后端没有刷新令牌协议，失效后必须重新登录；不能据此宣称自动续期或正式浏览器授权完成。草稿恢复依赖既有本机存储与账号/服务归属；未提交的申诉等临时私人输入在失效时清除。微信开发者工具完整编译、真实微信/论坛身份、Android 实体机和 Mac/iOS 仍待分别验收。

本车道代码、测试、README、Mac 交接和本日志须逐项同步至独立本地 Git 快照，提交号见根目录 `SESSION_LANES.md`。原目录、快照及服务器检出不自动同步；未推送或发布。
