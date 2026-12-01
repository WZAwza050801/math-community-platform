# Windows 开发暂停交接：L169 Flutter 楼层更正（2026-11-28）

## 当前断点

用户要求在就近检查点暂停。整个 Windows 阶段目标**尚未完成**，当前停在 Flutter 作者更正的初步实现和专项测试之后；不要将本记录视为完整验收。恢复时先读本文件、`../SESSION_LANES.md`、`../社区项目进度总表.md` 及 L168 工作记录，再登记新车道和写入范围。

目前网站和微信小程序已有作者楼层更正，网站支持按专题预审、站务通过或退回、保存原版本及证据通知；微信支持草稿隔离和未知回执查询。最新稳定工作见 `WINDOWS_WORKLOG_L167.md`、`WINDOWS_WORKLOG_L168.md`。

## L169 已做

- `app/lib/community_api.dart` 增加更正请求；`app/lib/account_draft_store.dart` 增加独立 `correction` 草稿位置，复用按账号、服务隔离和版本比较的存储。
- `app/lib/read_path.dart` 接入本人公开楼层和“我的楼层更正”入口及可恢复路由；`app/lib/correction_page.dart` 初步提供读取原楼、填写正文与理由、预览、保存本机草稿、查询旧回执、同一请求重试和读取审核记录。未知提交先查询，不匹配回执保留草稿；更正权限仍由后端再次检查。
- 相关测试为 `app/test/correction_api_test.dart`、`account_draft_store_test.dart`、`correction_navigation_test.dart`、`quote_navigation_test.dart`。目录中已有的其他代码和用户文件没有清理或回退。

## 已核对的证据

- Windows，根目录 `. .\enter-community-env.ps1`；Flutter 项目使用现有 SDK 和 `pubspec.lock`。执行 `flutter --no-version-check test --no-pub --concurrency=1 test/correction_api_test.dart test/account_draft_store_test.dart test/correction_navigation_test.dart test/quote_navigation_test.dart`：20 passed。覆盖原楼作者检查、旧后台保护、断网后查询、换号、保存失败不发送、错误回执、重试读取和退回记录；没有覆盖完整产品所有分支。测试后只修正了一处测试文件括号格式。
- 首次 `flutter --no-version-check analyze --no-pub` 发现测试文件一处风格提示，已修正；复跑静态检查无问题。Android 构建：`flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8995` 成功，生成 `app/build/app/outputs/flutter-apk/app-demo-8995-l169-debug.apk`，SHA-256 `0B39DFA2F5601AF5FB148515B8BD1BD228D6BAAE3B2B053FC2E824EED60A0AAD`；原 `app-debug.apk` 已恢复并校验，新包未安装。
- 本轮没有执行 Flutter 全量测试、Android 模拟器实机操作或三端更正联验，也没有运行网站/小程序全量测试；它们的最近完整结果见 L168/L167。`flutter devices` 仅显示 Windows、Chrome 和 Edge，未检测到 Android 设备；本机存在 `app01-poc` 模拟器配置，本轮未启动。

## 恢复后的优先顺序

1. 先独立复核 `correction_page.dart` 和路由，补充更正草稿放弃确认、并发页面写入、进程恢复、应用后台/前台、换号或注销、服务地址变化、无效回执及存储故障的交互测试；尤其使用实际 `CommunityApp` 的路由观察器验证确认对话框与返回保护。
2. 核对真实后端的预审、退回、恢复和通知，验证 Flutter 入口只对本人公开楼层出现，查看本人更正记录并返回原楼；保持旧版本历史与引用/证据失效规则。
3. 对最终代码重新运行 Flutter 全量测试、`analyze`、Android debug 构建和 `community-mobile/scripts/joint_acceptance.mjs`；扩展联合验收，使同一合成账号和问题的更正从 Flutter、微信和网站实际读取一致。可用时在隔离的 Android 模拟器/真机走查，记录长公式、网络中断及重复提交。
4. 继续清单中 Windows 可执行的剩余项；真实微信 AppID/真机、Android 真机、Mac/iOS、服务器及产品决策按原因分别交接。禁止自动推送、公开发布或修改正式服务器研究库。

## 运行环境与版本位置

- 原工程位于 `D:\数学研究平台开发\community-web`、`community-mobile`、`community-design`；独立 Git 快照 `community-local-baseline` 不会自动同步到原工程或服务器。此断点的快照号见根目录 `SESSION_LANES.md`，不含 APK、临时数据库和凭据。
- 本机演示 `http://127.0.0.1:8995` 仍运行 L164 后台（快照 `49ed932`），不会自动加载 L165–L169 的新后端。保存用户手头工作后才能重启并迁移；不能假称当前演示已经提供新更正功能。8995、8996、8999 各自独立，禁止误删或覆盖。
- 微信开发者工具停在 8995 游客新闻首页；L168 曾在隔离站提交合成更正并恢复首页，但 `SdkReport` 有连接关闭错误，正式账号与真机待验。截图和具体经过见 L168。
- Git 快照只在本机保存，没有推送或发布；Android 调试包只供模拟器访问 `10.0.2.2:8995`。Windows 与 Mac/服务器数据不自动同步。
