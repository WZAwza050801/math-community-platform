# Mathesis · iPhone 与 iPad · 系统适配与发布

[开发总入口](../DEVELOPMENT.md) · [原任务与验收](../../community-design/research/iOS首版项目规划书.md) · [跨端验收场景](../../community-design/research/移动端共用技术与验收手册.md)

从 [Mac 交接记录](MAC_HANDOFF.md) 与 [Flutter 共用说明](DEVELOPMENT.md) 开始。Windows 可做共用逻辑、测试样例与审核材料。iOS 构建安排在 Mac，按 [Flutter iOS 配置](https://docs.flutter.dev/platform-integration/ios/setup) 核对 Xcode、SDK 和项目实际采用的原生依赖工具。在 `community-mobile/app` 执行以下命令。

```sh
xcodebuild -version
flutter doctor -v
flutter pub get --enforce-lockfile
flutter devices
flutter build ios --simulator
```

首轮以 I01–I03 为目标。I04–I08 逐项补系统能力和 iPhone 证据。I09 可并行准备。I10 以后由发行负责人按 [Flutter 构建与分发](https://docs.flutter.dev/deployment/ios) 和 [TestFlight](https://developer.apple.com/testflight/) 准备团队权限。IX1 用于单独核验 iPad 与手写笔体验。

## 选一项开始

复制整段给开发者或 Codex。前置编号用于核对依赖，带 X 的项目是建议扩展，尚未列入原进度表。

| 编号 | 待办 | 前置任务 |
| --- | --- | --- |
| [I01](#i01) | 确认 iOS 构建条件及责任人 | C01 |
| [I02](#i02) | 运行首个 iPhone 构建 | I01、F01 |
| [I03](#i03) | 适配 iPhone 导航及可点击设计稿 | I02、F02、F07 |
| [I04](#i04) | HTTPS 链接指向具体楼层 | I02、F05、C02 |
| [I05](#i05) | 系统浏览器登录和 Keychain | I04、F09、C04 |
| [I06](#i06) | 打开来源、分享与受限附件 | I04、F11、C03 |
| [I07](#i07) | 前后台、草稿、键盘及中断 | I03、I05、F10 |
| [I08](#i08) | 真实用户旅程与 VoiceOver | I03、I04、I05、I06、I07、F12、F13 |
| [I09](#i09) | 审核、隐私资料与注销走查 | I05、F13、C07 |
| [I10](#i10) | 签名归档并通过 TestFlight 试用 | I08、I09、F14 |
| [I11](#i11) | 提交 App Store 并准备止损 | I10、C08 |
| [I12](#i12) | 首周 iOS 维护交接 | I11 |
| [IX1](#ix1) | iPad 分屏与触控笔（建议扩展） | I03、FX5 |

<a id="i01"></a>

### I01 · 确认 iOS 构建条件及责任人

```text
请接手 Mathesis 的 I01「确认 iOS 构建条件及责任人」。在 community-mobile/app 工作，先读所在目录的 README，核对 C01 的实际交付和当前实现。
检查 MAC_HANDOFF.md、ios/Runner.xcworkspace、pubspec.lock。

【工具和测试条件】
Mac、Xcode、Flutter、可用的 Mac、Xcode 命令行工具、模拟器清单与团队权限清单。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
核对 macOS、Xcode、iOS SDK、Flutter、Dart 和原生依赖管理方式。分别列出模拟器、真机、签名和发行所需责任人及当前缺口。

【验收标准】
- 交付可重现的环境清单，区分能跑模拟器、能装实体机、能上传发行三个层级。团队凭据不进入文档。
- 记录 flutter doctor -v、xcodebuild -version、flutter devices 输出摘要。分别指出可做模拟器、真机、归档及分发的条件。

【验证和交付】
在 Mac 执行 xcodebuild -version、flutter doctor -v、xcrun simctl list devices available 并脱敏记录。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i02"></a>

### I02 · 运行首个 iPhone 构建

```text
请接手 Mathesis 的 I02「运行首个 iPhone 构建」。在 community-mobile/app 工作，先读所在目录的 README，核对 I01、F01 的实际交付和当前实现。
检查 ios/Runner.xcworkspace、ios/Runner/Info.plist、lib/main.dart。

【工具和测试条件】
Mac、Xcode、Flutter、Xcode Simulator、可访问的本机合成站。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
按现有依赖配置恢复工程，先构建模拟器包并启动一个 iPhone 机型。检查开发目标、入口和测试站，发现依赖问题保留首个报错及修复依据。

【验收标准】
- 模拟器从冷启动进入新闻，打开讨论和题目再返回。无网时能看到重试。记录模拟器版本与截图，实体机结果另记。
- flutter build ios --simulator 并用目标模拟器打开新闻。若真机签名未齐，明确记录模拟器产物和待测真机构建。

【验证和交付】
运行 flutter pub get --enforce-lockfile、flutter build ios --simulator，再按共用说明选择设备运行。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i03"></a>

### I03 · 适配 iPhone 导航及可点击设计稿

```text
请接手 Mathesis 的 I03「适配 iPhone 导航及可点击设计稿」。在 community-mobile/app 工作，先读所在目录的 README，核对 I02、F02、F07 的实际交付和当前实现。
检查 lib/main.dart、lib/read_path.dart、test/community_position_test.dart。

【工具和测试条件】
Mac、Xcode、Flutter、Xcode Simulator、现有设计稿、紧凑与标准尺寸的 iPhone。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
逐屏按原版核对导航、四个标签各自返回栈、安全区、侧滑返回和动态字号。专测从第三楼打开题目、查看来源后返回，补一条导航回归。

【验收标准】
- 切换标签保留阅读位置，侧滑一次只返回一层。刘海和底部栏不挡按钮，大字号标题可读。附两种尺寸的截图和差异。
- T01/T11，安全区内所有关键动作可点，从来源侧滑回原楼。增大文字后标题/按钮可读。草稿场景在 I07 复验。

【验证和交付】
运行 flutter test test/community_position_test.dart test/search_position_test.dart，并在模拟器完成 T01、T11。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i04"></a>

### I04 · HTTPS 链接指向具体楼层

```text
请接手 Mathesis 的 I04「HTTPS 链接指向具体楼层」。在 community-mobile/app 工作，先读所在目录的 README，核对 I02、F05、C02 的实际交付和当前实现。
检查 ios/Runner/、lib/read_path.dart、lib/main.dart。

【工具和测试条件】
Mac、Xcode、Flutter、Associated Domains、受控域名的 AASA、获授权团队与 Bundle ID、iPhone。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
与域名负责人确认 apple-app-site-association 的路径范围。统一解析 Universal Links 冷启动和热启动，校验主题、楼层、当前可见性和未知路径。

【验收标准】
- 安装时从允许的链接进入目标楼层，未安装时可走网页。过期或撤下时只显示状态。未验证域名不能自动触发敏感操作。
- 从信息/系统外部入口点链接，安装时定位 102/3，未安装能读网页。记录实际域名与安装版本，网页同域内点击行为单独记。

【验证和交付】
在真机从应用外点击同一 HTTPS 链接，分别记录冷启、热启、撤下、无应用四组 T05 结果。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i05"></a>

### I05 · 系统浏览器登录和 Keychain

```text
请接手 Mathesis 的 I05「系统浏览器登录和 Keychain」。在 community-mobile/app 工作，先读所在目录的 README，核对 I04、F09、C04 的实际交付和当前实现。
检查 ios/Runner/、lib/community_api.dart、lib/main.dart。

【工具和测试条件】
Mac、Xcode、Flutter、ASWebAuthenticationSession、Keychain、C04 测试服务、iPhone。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
用系统认证会话承接 F09，核验回调和原始登录请求的对应关系。凭据存入 Keychain，按账号和服务隔离。测试取消、重入、过期、撤销和退出后冷启动。

【验收标准】
- 账号与网页一致。取消回到原楼且保留草稿，重复回调不覆盖新会话，撤销后不能继续操作。日志没有令牌。
- 真机完成一次网页登录/回到编辑目标。重放回调失败，锁屏回来无泄露，第二账号看不到第一人的内容。

【验证和交付】
运行 flutter test test/auth_receipt_test.dart test/session_expiry_test.dart，并在 iPhone 按 T04 复核。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i06"></a>

### I06 · 打开来源、分享与受限附件

```text
请接手 Mathesis 的 I06「打开来源、分享与受限附件」。在 community-mobile/app 工作，先读所在目录的 README，核对 I04、F11、C03 的实际交付和当前实现。
检查 lib/attachments.dart、lib/read_path.dart、ios/Runner/。

【工具和测试条件】
Mac、Xcode、Flutter、系统浏览器、系统分享面板、Quick Look 或现有预览器、iPhone。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
为公开出处、授权图片和受限 PDF 分别处理打开方式。仅分享允许外发的规范链接。处理失效、取消与退到后台，再次显示时校验权限并清理失效临时文件。

【验收标准】
- 分享面板不会带出下载令牌或私密文件。取消后定位原楼。过期提示可返回，退出账号后无法重开缓存。若支持 iPad，另验弹出位置。
- 授权 PDF 真机可读并回原楼。拒绝图片授权可继续纯文本，过期附件不会导出。新分享不带临时票据/私有标题。

【验证和交付】
运行 flutter test test/attachment_http_test.dart test/attachment_navigation_test.dart，并在设备核对实际分享内容。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i07"></a>

### I07 · 前后台、草稿、键盘及中断

```text
请接手 Mathesis 的 I07「前后台、草稿、键盘及中断」。在 community-mobile/app 工作，先读所在目录的 README，核对 I03、I05、F10 的实际交付和当前实现。
检查 lib/account_draft_store.dart、lib/reply_draft_store.dart、lib/read_path.dart。

【工具和测试条件】
Mac、Xcode、Flutter、iPhone 软键盘、后台与进程中断条件、隔离测试账号。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
输入带引用的长公式，依次切后台、锁屏、中断进程和切换账号。恢复时确认目标与登录状态，检查已有回执，避免自动提交。处理敏感页面的任务切换预览。

【验收标准】
- 键盘不遮挡提交或错误提示。被中断后原账号可继续编辑，新账号看不到原草稿。已受理的提交不产生第二条。
- 打断提交后重开仅一条待审项。键盘不挡公式输入与提交，返回能留稿。切账号后无原私有视图。

【验证和交付】
运行 flutter test test/account_draft_navigation_test.dart test/intent_target_recovery_test.dart，记录 T06、T07 中断与恢复。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i08"></a>

### I08 · 真实用户旅程与 VoiceOver

```text
请接手 Mathesis 的 I08「真实用户旅程与 VoiceOver」。在 community-mobile/app 工作，先读所在目录的 README，核对 I03、I04、I05、I06、I07、F12、F13 的实际交付和当前实现。
检查 test/、MAC_HANDOFF.md、../ACCEPTANCE.md。

【工具和测试条件】
Mac、Xcode、Flutter、iPhone 真机、VoiceOver、动态字体、弱网条件。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
让测试者独立从分享进入第三楼，读公式、引用、发帖、查询结果、举报和退出。覆盖标准与紧凑宽度，记录焦点顺序、读法、横向滚动和网络恢复。

【验收标准】
- 打开读屏后可完成核心流程，长公式可单独浏览，重要提示可听见。机型、系统、构建、网络和缺陷均可追溯。iPad 覆盖单列。
- T01、T04–T11 对应操作有 iOS 证据。另一会员能在网页读到同一楼。最大测试字号下仍可报告内容。

【验证和交付】
按 T01–T12 逐场景登记，通过项附设备证据，缺设备的项目标为未测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i09"></a>

### I09 · 审核、隐私资料与注销走查

```text
请接手 Mathesis 的 I09「审核、隐私资料与注销走查」。在 community-mobile/app 工作，先读所在目录的 README，核对 I05、F13、C07 的实际交付和当前实现。
检查 ios/Runner/Info.plist、pubspec.lock、lib/main.dart。

【工具和测试条件】
Mac、Xcode、Flutter、实际 SDK 清单、隔离账号、审核材料模板。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
核对数据用途、第三方 SDK、用户生成内容处理、举报屏蔽、申诉联系和账号注销。用合成数据写出审核人员可复现的路径，标明校内服务可访问范围。

【验收标准】
- 权限用途能映射到具体能力，取消权限仍能读公开内容。删除入口和后果可理解。审核路径未解决时注明阻塞，保持现有校内访问控制。
- 评审人员可在样例数据见到举报/屏蔽并联系支持，测试账号可从 App 发起注销。实际网络请求与隐私申报相符。

【验证和交付】
用一次性测试账号走 T08 和 T10，将材料与实际构建逐项比对。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i10"></a>

### I10 · 签名归档并通过 TestFlight 试用

```text
请接手 Mathesis 的 I10「签名归档并通过 TestFlight 试用」。在 community-mobile/app 工作，先读所在目录的 README，核对 I08、I09、F14 的实际交付和当前实现。
检查 pubspec.yaml、ios/Runner.xcworkspace、F14 候选清单。

【工具和测试条件】
Mac、Xcode、Flutter、获授权的开发者团队、证书和描述文件、App Store Connect、TestFlight。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
核对 Bundle ID、版本和构建号。按候选提交归档，确认环境和签名。只有获得授权后才上传 TestFlight 和添加指定成员，记录处理状态与反馈入口。

【验收标准】
- 获准测试者能安装对应构建并完成登录、读题和提交。归档、构建号和回退计划对应同一提交。未安装验收时保留待测。
- 另一台授权设备从 TestFlight 安装正确版本，冷启、登录和楼层链接均可用。分开登记上传、处理可测和已安装。

【验证和交付】
签名条件满足且获准后用 Xcode Archive 或 flutter build ipa --dart-define=COMMUNITY_ORIGIN=获批测试地址，核对实际 TestFlight 安装记录。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i11"></a>

### I11 · 提交 App Store 并准备止损

```text
请接手 Mathesis 的 I11「提交 App Store 并准备止损」。在 community-mobile/app 工作，先读所在目录的 README，核对 I10、C08 的实际交付和当前实现。
检查 I09 材料、I10 构建编号、C08 开关记录。

【工具和测试条件】
Mac、Xcode、Flutter、App Store Connect、已核准发行账号和时间窗、值班计划。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
核对截图、年龄分级、区域、内容许可、测试路径和服务可访问性。准备送审说明、驳回处理与暂停分发预案。仅在负责人明确授权后提交或放量。

【验收标准】
- 分别记录提交、审核结论、可下载和安装实测状态。异常时可暂停放量、限制写入并提供修复路径，已有公开阅读有明确降级行为。
- 获准发布后，用正式版本走 T05/T12/T13。审核等待或驳回以实际状态交接。已安装用户的修复路径经演练。

【验证和交付】
先演练 T12，获准上线后实测 T13，记录地区、版本及日期。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="i12"></a>

### I12 · 首周 iOS 维护交接

```text
请接手 Mathesis 的 I12「首周 iOS 维护交接」。在 community-mobile/app 工作，先读所在目录的 README，核对 I11 的实际交付和当前实现。
检查 I11 版本记录、崩溃归档与交接表。

【工具和测试条件】
Mac、Xcode、Flutter、Xcode Organizer、授权统计、脱敏反馈清单。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
汇总首周崩溃、登录中断、系统分享、VoiceOver 和提交失败。按系统版本和构建定位，检查符号化结果，给每个高优先问题安排负责人及复测版本。

【验收标准】
- 交付七天样本数、失败率或未采集原因、未解决项和升级路径。接班人能查到对应归档，按步骤复测。
- 写明时间窗、样本量与无法测得的数据。值班人能查相同 build 的符号、内容批次和应急开关。

【验证和交付】
抽查一项匿名反馈与构建号的对应关系，复跑受影响旅程并标明验证设备。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="ix1"></a>

### IX1 · iPad 分屏与触控笔（建议扩展）

```text
请接手 Mathesis 的 IX1「iPad 分屏与触控笔」。在 community-mobile/app 工作，先读所在目录的 README，核对 I03、FX5 的实际交付和当前实现。
检查 ios/Runner.xcodeproj、lib/ 下的白板与空间组件（待建）。

【工具和测试条件】
Mac、Xcode、Flutter、支持的 iPad 机型、适配的 Apple Pencil、另一台协作设备。

【开发步骤】
复用共用 Dart 业务。模拟器、iPhone 和 iPad 的结果分开记。没有 Mac 时只准备可离线完成的材料。
先确认目标设备支持设置，再验证分屏、旋转、键盘、笔尖书写、手掌接触和双指缩放。与 FX5 共用同步协议，记录不同输入类型和延迟。

【验收标准】
- 手指平移不产生多余笔迹。写公式时另一台设备能连续跟随，旋转和重连后坐标仍一致。缺实体笔时只报告触屏结果。

【验证和交付】
在两台设备上录制同一笔画，标注客户端与网络条件、延迟和丢笔情况。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```
