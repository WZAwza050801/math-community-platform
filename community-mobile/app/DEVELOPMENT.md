# Mathesis · Flutter · 苹果与安卓共用功能

[开发总入口](../DEVELOPMENT.md) · [原任务与验收](../../community-design/research/App共用功能与任务清单.md) · [跨端验收场景](../../community-design/research/移动端共用技术与验收手册.md)

苹果和安卓共用 `lib/`、`test/`、`pubspec.yaml` 与锁文件。共用层负责阅读、编辑、消息和权限状态。系统登录、密钥保管、文件、链接与签名分别按 [Android](ANDROID_TASKS.md) 和 [iOS](IOS_TASKS.md) 执行。先以现有测试和源码核实历史记录，尤其是 `lib/correction_page.dart` 已有更正页面。

## 本地开发

在 `community-mobile/app` 使用项目记录的 Flutter 3.50.1、Dart 3.14.0 基线，先核对实际 SDK 和锁文件。可用 VS Code 或 Android Studio。首次构建不要顺手升级依赖。

```sh
flutter doctor -v
flutter pub get --enforce-lockfile
flutter analyze
flutter test --concurrency=1
flutter devices
```

启动时将下列 DEVICE_ID 和示例域名替换为实际测试值。模拟器本机调试可按项目配置选 Android 的 `10.0.2.2` 或 iOS 模拟器的 `127.0.0.1`。实体机使用授权且可访问的 HTTPS 测试站，保持证书校验。

```sh
flutter run -d DEVICE_ID --dart-define=COMMUNITY_ORIGIN=https://campus.example.org
```

## 顺序与责任

1. 先核对 [接口清单](../contracts/DEVELOPMENT.md) 的 C04，做 F09 会话状态与测试替身。D05、I05 分别接系统能力。F11 可以独立用合成内容验证。
2. 接入 F10、F13，回归两种系统。先用 F14 固定候选源码，再由 D10 与 I10 产生对应构建回执。最后汇合双端结果，避免相互等待。
3. FX1–FX5 单独评估排期。App 只展示被授权的数据。专家审校、资质管理和后台批准仍沿用网页权限。

## 选一项开始

复制整段给开发者或 Codex。前置编号用于核对依赖，带 X 的项目是建议扩展，尚未列入原进度表。

| 编号 | 待办 | 前置任务 |
| --- | --- | --- |
| [F09](#f09) | 通用登录与会话界面 | F02、C04 |
| [F10](#f10) | 带数学内容的主题、引用与重投 | F05、F09、C05 |
| [F11](#f11) | 渲染数学块与文件入口 | F05、F06 |
| [F13](#f13) | 举报、屏蔽、申诉和账号注销 | F12、C06、C07 |
| [F14](#f14) | 冻结双平台发布候选 | F08、F10、F11、F13、C08 |
| [FX1](#fx1) | 校园题库与概念出处（建议扩展） | C03、CX1、F11 |
| [FX2](#fx2) | 更正提交与通知回访（建议扩展） | C05、F09 |
| [FX3](#fx3) | 分享、好友与私信（建议扩展） | F09、CX2、CX3 |
| [FX4](#fx4) | 研究空间、任务与协作文档（建议扩展） | F09、CX4 |
| [FX5](#fx5) | 多人白板与平板手写（建议扩展） | FX4、CX4 |

<a id="f09"></a>

### F09 · 通用登录与会话界面

```text
请接手 Mathesis 的 F09「通用登录与会话界面」。在 community-mobile/app 工作，先读所在目录的 README，核对 F02、C04 的实际交付和当前实现。
检查 lib/community_api.dart、lib/main.dart、lib/account_draft_store.dart。

【工具和测试条件】
Git、Flutter 与 Dart、两个隔离账号、可控制过期与刷新结果的 C04 服务。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
补齐未登录、待验邮、已登录、过期和取消授权状态。共用层定义系统浏览器、凭据读写和退出的接口，先用测试替身。合并并发刷新请求，丢弃旧会话响应。

【验收标准】
- 用户登录后回原目标。两个并发过期请求至多触发一次刷新，失败可再次登录。A 的旧 401 不会退出 B，切换服务后不显示另一服务的草稿。
- 用测试适配器模拟取消和两次并行 401，只触发一次刷新。过期回原页面且未自动发帖。真实回调分别依赖 I05、D05。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/auth_receipt_test.dart test/session_expiry_test.dart test/private_operation_race_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="f10"></a>

### F10 · 带数学内容的主题、引用与重投

```text
请接手 Mathesis 的 F10「带数学内容的主题、引用与重投」。在 community-mobile/app 工作，先读所在目录的 README，核对 F05、F09、C05 的实际交付和当前实现。
检查 lib/read_path.dart、lib/reply_draft_store.dart、lib/community_api.dart。

【工具和测试条件】
Git、Flutter 与 Dart、有预审开关的 C05 测试服务、长证明和引用样例。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
复核“新问题”和“证明尝试”的分类、Markdown 源码、公式、引用预览与自动编目反馈。处理丢失回执和被退回后的修订。用同一请求标识查收，只有未收才重试。

【验收标准】
- 预览和已发内容一致。账户、服务、目标各自隔离。超时后不重复发帖，退回可编辑，待审与公开状态清楚，新题无档案编号也有后续状态。
- T06/T07，响应丢失只产生一个主题或楼层，退回可修订。切账号不见原草稿。由独立平台集成卡记录真实作者读回。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/intent_target_recovery_test.dart test/quote_navigation_test.dart test/reply_draft_store_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="f11"></a>

### F11 · 渲染数学块与文件入口

```text
请接手 Mathesis 的 F11「渲染数学块与文件入口」。在 community-mobile/app 工作，先读所在目录的 README，核对 F05、F06 的实际交付和当前实现。
检查 lib/read_path.dart、lib/attachments.dart、pubspec.yaml。

【工具和测试条件】
Git、Flutter 与 Dart、项目锁定的 flutter_math_fork、图片和 PDF 样例、两种系统设备。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
复用数学组件显示行内、块级、多行、损坏公式和代码。保留可复制的 LaTeX 源文。抽出文件打开与失权后的清理接口，分别交给 D06、I06 适配。

【验收标准】
- 窄屏公式局部滚动，错误可回看原始表达式。附件过期有提示，退出或失权会清理临时文件。读屏可获得可理解的文本，返回原楼位置。
- 行内/块级公式、金额、代码正确区分。预览长公式无整页横滚。未授权时不调用文件打开器，预览失败仍可返回来源。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/attachment_http_test.dart test/attachment_navigation_test.dart test/image_upload_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="f13"></a>

### F13 · 举报、屏蔽、申诉和账号注销

```text
请接手 Mathesis 的 F13「举报、屏蔽、申诉和账号注销」。在 community-mobile/app 工作，先读所在目录的 README，核对 F12、C06、C07 的实际交付和当前实现。
检查 lib/report_store.dart、lib/read_path.dart、lib/main.dart。

【工具和测试条件】
Git、Flutter 与 Dart、C06 与 C07 隔离站、两名会员、两个站务角色。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
补齐楼层举报、作者屏蔽、解除、我的申诉、联系站务和注销流程。检查重复提交及离线恢复，账号退出与注销分别处理，未确认注销前不显示成功。

【验收标准】
- 本人可查进度，旁人无明细，原处理人无法复核。另一账号看不到上一个账号的存稿。注销测试账号后旧设备失去操作权限。
- 普通人看不到私有处罚。重复申诉无重复记录，撤销只冲销一次。屏蔽后个人流不再展示目标，新账号不继承屏蔽。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/report_cleanup_test.dart test/report_unsent_failure_test.dart test/report_draft_navigation_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="f14"></a>

### F14 · 冻结双平台发布候选

```text
请接手 Mathesis 的 F14「冻结双平台发布候选」。在 community-mobile/app 工作，先读所在目录的 README，核对 F08、F10、F11、F13、C08 的实际交付和当前实现。
检查 pubspec.yaml、pubspec.lock、test/、../ACCEPTANCE.md。

【工具和测试条件】
Git、Flutter 与 Dart、C08 兼容矩阵、Android 构建机及 Mac、受控测试服务。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
先冻结同一代码提交、依赖锁、候选版本和接口能力，跑全套 Dart 测试和跨端联验。记录旧包读新服务、停写、恢复和撤下结果。把同一候选交 D10 和 I10 构建，收齐两端证据后再关闭本卡。

【验收标准】
- 交付候选清单、两端构建号与校验记录、缺陷分级和回退版本。若只完成单端构建，另一端保留待验。候选冻结与批准发布分开记录。
- 通用用例 T01–T12 各有通过证据或指向具体平台卡。缺少真实平台结果仅能标‘通用层通过’。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/api_transport_test.dart test/widget_test.dart test/session_disk_expiry_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="fx1"></a>

### FX1 · 校园题库与概念出处（建议扩展）

```text
请接手 Mathesis 的 FX1「校园题库与概念出处」。在 community-mobile/app 工作，先读所在目录的 README，核对 C03、CX1、F11 的实际交付和当前实现。
检查 lib/catalog.dart、lib/read_path.dart、lib/community_api.dart。

【工具和测试条件】
Git、Flutter 与 Dart、CX1 授权样例、手机和平板尺寸模拟器。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
接入校内题库列表和详情，复用现有目录。在同一页面按序展示题面、必要定义、概念出处、引文页码与审校状态，按权限显示反馈操作。缺失内容明确提示待补。

【验收标准】
- 题号、搜索命中、原文来源和状态与同一用户的网页一致。总量按服务返回，窄屏不溢出。撤权再打开或换号后无法回看原正文。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/search_position_test.dart test/community_position_test.dart test/api_transport_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="fx2"></a>

### FX2 · 更正提交与通知回访（建议扩展）

```text
请接手 Mathesis 的 FX2「更正提交与通知回访」。在 community-mobile/app 工作，先读所在目录的 README，核对 C05、F09 的实际交付和当前实现。
检查 lib/correction_page.dart、lib/read_path.dart、lib/community_api.dart。

【工具和测试条件】
Git、Flutter 与 Dart、可切换 postCorrection 能力的隔离后端。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
先核对现有更正页面与通知入口。补能力缺失、服务端已受理但超时、原楼变化、审核通知到达时存在未发草稿四种情景。旧服务不确定时保留草稿并提示。

【验收标准】
- 通知能回到本人更正记录且不覆盖新草稿。查到不可核验的记录不重发。两端以同一个受理编号和状态展示。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/correction_api_test.dart test/correction_navigation_test.dart test/notification_receipt_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="fx3"></a>

### FX3 · 分享、好友与私信（建议扩展）

```text
请接手 Mathesis 的 FX3「分享、好友与私信」。在 community-mobile/app 工作，先读所在目录的 README，核对 F09、CX2、CX3 的实际交付和当前实现。
检查 lib/main.dart、lib/read_path.dart、lib/community_api.dart。

【工具和测试条件】
Git、Flutter 与 Dart、CX2 和 CX3 合成响应、两个账号及系统分享测试设备。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
复用个人主页做好友请求、私信、未读角标与转发。统一解析题目、名片和空间邀请，接收时再次校验。系统分享只传允许外发的链接，入组要有确认步骤。

【验收标准】
- 两台设备聊天与转发后能定位同一题，重复事件不多记未读。已过期的邀请明确失效。被屏蔽或未获权限的用户读不到内容。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/public_profile_test.dart test/notification_receipt_test.dart test/private_operation_race_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="fx4"></a>

### FX4 · 研究空间、任务与协作文档（建议扩展）

```text
请接手 Mathesis 的 FX4「研究空间、任务与协作文档」。在 community-mobile/app 工作，先读所在目录的 README，核对 F09、CX4 的实际交付和当前实现。
检查 lib/main.dart、lib/read_path.dart、lib/community_api.dart。

【工具和测试条件】
Git、Flutter 与 Dart、CX4 授权接口、可断网的两台设备、合成空间。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
先做空间列表、任务负责人、证明步骤、提及和群聊，再按服务能力接文档协作。使用服务端定义的快照与增量恢复方式，保留编辑冲突和只读提示。

【验收标准】
- 两名成员分别改任务与证明步骤后顺序一致。切到后台再回来能补齐消息，无静默覆盖。退组后停止同步并清理该空间的私有缓存。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/notification_receipt_test.dart test/private_operation_race_test.dart test/api_transport_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="fx5"></a>

### FX5 · 多人白板与平板手写（建议扩展）

```text
请接手 Mathesis 的 FX5「多人白板与平板手写」。在 community-mobile/app 工作，先读所在目录的 README，核对 FX4、CX4 的实际交付和当前实现。
检查 lib/ 下的空间组件与同步适配层（待建）、test/。

【工具和测试条件】
Git、Flutter 与 Dart、CX4 白板样例、Flutter DevTools、安卓触屏及 iPhone，手写笔与 iPad 按可用性另测。

【开发步骤】
共用业务写在 Dart 层，保留两端平台适配。按现有设计处理加载、空、失败和重试。
用统一画布坐标处理笔画、缩放、双指平移与笔触取消。本地先画，远端增量显示未完成的笔迹。恢复连接时从已确认版本补齐，历史查看与导出按角色限制。

【验收标准】
- 甲按住书写时乙在抬笔前看到线条。缩放和旋转后同一公式仍对齐，断线重连无重复笔画，历史版本可辨。报告输入延迟、同步延迟及样本量，标出未测的笔和设备。

【验证和交付】
在 App 目录运行 flutter analyze 和 flutter test --concurrency=1 test/api_transport_test.dart test/private_operation_race_test.dart test/widget_test.dart，新增行为补回归测试。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```
