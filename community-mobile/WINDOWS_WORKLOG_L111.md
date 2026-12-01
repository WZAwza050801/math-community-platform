# L111 小程序实际引用回复与三端引用来源

日期：2026-11-27，Windows、Python 3.12/uv.lock、Node 22、Flutter 3.50.1，微信开发者工具 Nightly 2.01.2601082 游客模式，Android API 35 只读 AVD。所有发表与撤下操作仅在独立临时 SQLite 上使用合成账号和内容；没有上传、发布或修改真实研究库。

## 发现与实现

小程序实际以合成账号发表讨论引用后发现：网站 API 正确返回 `quoteRef`，但网页、小程序、Flutter 的讨论阅读页面均未展示该字段，读者无法从回复确认或返回被引用的楼层。

- 网页 `site_app/templates/discussion.html` 显示公开来源的讨论编号、楼号与摘录，链接按编号指向原楼；来源不可用时不输出摘录或链接。服务端已有权限和状态核验，HTML 对摘录正常转义。
- 小程序 `utils/read_model.js` 只保留明确 `visible`、正整数 ID 的引用内容；`pages/discussion/detail.{js,wxml}` 显示并打开原楼，页面不可见或载入时忽略旧操作。`app.wxss` 提供引用区域。
- Flutter `lib/read_path.dart` 在楼层正文前显示可点击的公开引用及“查看原楼”，对无效 ID、非公开或未知状态显示不可用，不显示摘录。进入目标楼层再次读取服务器；页面返回和前后台恢复重新读取。页面始终显示上次成功读取的快照，不提供实时推送撤下。
- 新增网页权限/撤下测试、小程序阅读导航测试以及 Flutter `test/quote_navigation_test.dart`。三个端的 README 与共享契约说明更新。

## 实际联合走查

- 在 127.0.0.1:18951 独立服务和临时库中，微信开发工具输入合成邮箱和密码并点击登录，当前账号为 `user-a`；从讨论 102 第 3 楼点击“提出质疑”、输入 `L111 synthetic quote reply compactness test.` 并提交，返回公开第 12 楼。再次点击提交后服务端只存在同一条回复，`quoteRef` 指向 102/3；Q-A 仍为 `pending_verification`。
- 网页合成账号登录后 `/api/v1/me` 返回同一 `user-a`；网页 HTML 与公开 API 读到 102/12、正文和 102/3 引用。修改后开发工具重新编译，小程序页面展示引用并实际点击回到 102/3。
- Android 35 只读 AVD 安装临时指向独立服务的 APK；合成账号登录成功，阅读 102/12，画面显示同一正文和引用，点击引用进入第 3 楼。此临时包的可点击文字样式与最终包仅差后补的“查看原楼”颜色/提示；最终样式另有 widget 回归。
- 独立库临时撤下 102/3 后，网页重新读取显示来源不可用、不再显示引用入口；小程序重新打开 102/12 后引用状态为 `withdrawn`、无摘录；随后将该合成楼层恢复。Flutter 隐藏撤下和未知状态的测试通过，未在 Android GUI 操作撤下。
- 预览工具原先没有社区缓存；测试完成只清理本轮生成的空/合成会话，恢复原本的 8000 演示连接；本轮 AVD 和 18951 临时服务已停止，原 8000 用户预览服务保留。

## 测试与构建

- 网站 `uv run --locked pytest -q`：197 passed，1 条既有弃用警告；其中引用显示/撤下权限专项 6 passed。
- 小程序 `node --test`：250 passed、1 skipped；之后新增的无效来源断言单独通过。`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- Flutter `flutter test --concurrency=1 --reporter expanded`：191 passed、2 跨端用例跳过；全量测试启动后补充了链接提示文字和一个未知状态用例，随后 `flutter test test/quote_navigation_test.dart --concurrency=1 --reporter expanded` 3 passed。`flutter analyze` 无问题。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验通过、账号与问题和楼层一致、重复请求和原题待核验状态核对通过；此脚本与上述 GUI 联验是两份隔离库。
- 最终 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功。`app/build/app/outputs/flutter-apk/app-debug.apk` 226,532,901 字节，SHA-256 `5AB1BC5AD64F5B4AA104C59EB6FA6D3FF3B4BEB9D168DAAAFE3B6A32173F72E2`；将该最终包安装到只读 AVD，显示“已与网站首页对齐”，无 adb reverse。原旧版演示包备份在系统临时目录 `community-l111-preserved-demo.apk`，不属于源码快照。

## 限制与交接

尝试启动独立无头 Chrome 做网页视觉复验时，自动审批拒绝了该启动命令（策略阻止）；本轮网页依据服务端 HTML、权限测试及登录 API，不声称独立浏览器视觉验收。微信的真实平台登录、体验版、手机真机及自动化跳转稳定性，Android 实体机，Mac/iOS，以及真实论坛/邮箱/正式部署仍待相应条件。原工程与 `community-local-baseline`、服务器是独立副本，本轮需将代码、测试和文档单独复制到本地快照并校验，不推送或发布。
