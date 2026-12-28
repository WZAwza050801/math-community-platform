# Mac / iOS 交接

> [iOS 开发工具、逐项提示词与验收](IOS_TASKS.md) · [Flutter 共用任务](DEVELOPMENT.md)

L167 讨论楼层新增更正次数显示；Mac 阶段用同版后台核对公开、预审和撤下后的阅读与 VoiceOver。Flutter 暂无编辑和审核入口；Windows 结果不代表 iOS 已验。

L166 档案事件展示来源楼层版本变化、未知或不可用提示；Mac 阶段先升级后台和迁移旧库，再验证 iOS 文字布局、旁白及来源返回。历史事件不自动补录版本；Windows 验收不代表 iOS 已验。

L165 引用阅读支持原楼已变化或旧版本无法核对的提示，隐藏摘录并保留仍公开的原楼链接。Mac 阶段需先用同版后台执行数据库迁移，再验证旧引用、版本变化、原楼撤下和 VoiceOver；Windows 测试不代表 iOS 已验。

L164 Windows 为最新后台建立本机 8995 合成演示，Android 模拟器包只能在 Windows 模拟器通过 `10.0.2.2:8995` 访问；Mac 阶段应从同一源码快照自行启动本地服务，使用该 Mac 可达的地址并完成 iOS 验收。各机器数据库与服务不会自动同步。

L163 共用本人风评显示中文申诉状态，遇到未知状态显示“状态待核对”。Mac 阶段应核对 iOS 的长状态文本、VoiceOver、换号与重读；Windows 模拟器结果不代表 iOS 已验。

L162 将申诉结果放到输入框旁，修改输入会清除旧回执；Mac 阶段需在 iOS 模拟器及真机核对键盘遮挡、长提示、VoiceOver、账号切换和网络失败。Windows Android 模拟器的验收不能代替 iOS 实测。

L161 共用申诉界面区分已有申诉、新提交及回执未确认，保留本次输入并提示提交后的新修改未送达；Mac 阶段须在 iOS 模拟器和真机核对换号、重复提交、键盘与弱网。Windows 测试和 Android 构建不代表 iOS 验收。

L154 共用专题、讨论和本人发表显示主题类型；iOS 阶段须验证旧数据、未知类型、撤下、前后台和账号切换后的显示与清除，以及窄屏与 VoiceOver。Windows 测试和 Android 构建不代表 iOS 已验。

L153 共用发帖页增加可选主题类型、服务能力及回执检查和旧草稿兼容；Mac 阶段须用隔离站在 iOS 模拟器和真机验证选择、键盘、旧版升级、无回执重试、旧服务、账号切换及草稿恢复。Windows Flutter 测试和 Android 构建不代表 iOS 已验。

L146 发主题的问题编号改为可选，旧版本地草稿恢复时仍显示原固定关联 Q-A，未确认提交先查状态再重试；Mac 阶段需在 iOS 模拟器及真机验证旧版升级、账号切换、无关联新问题、指定已有编号和网络中断重试。Windows 测试及 Android 构建不代表 iOS 已验。

L135 搜索新增全部、问题、新闻和讨论范围及键盘搜索动作；L137 加入搜索结果返回定位，L139 加入专题讨论返回定位；L141 加入前后台切换后重新核对和定位，L142 在系统保留恢复状态时支持进程回收后的列表恢复，L143 增加专题与搜索回顶入口，Windows Android 模拟器只走查单页。Windows Flutter 测试不能替代 iOS 实测；Mac 阶段须核对键盘、窄屏、长列表重排、回顶、前后台、系统回收与返回定位、VoiceOver 和实体设备，并确认系统何时保留恢复数据。

L132 更新 Flutter 专题目录和详情的返回重读、前台恢复及分页；Mac 阶段须在 iOS 模拟器与真机核对分页、置顶变化、专题撤下、返回原列表位置及网络失败，Windows Flutter 测试和 Android 构建不能代替 iOS 实测。

L133 已加入专题“最新发表 / 最近活动”和触底自动加载；L134 加入研究方向折叠。iOS 阶段须实测触摸、快速切换、滚动、前后台、折叠状态及 VoiceOver。

L125 在共用讨论页加入取消赞同和请求中保护。Mac 阶段须用同一代码版本和隔离站验证 iOS 上赞同、取消、弱网重试、账号切换及离页回执；Windows 的测试和 Android 构建不是 iOS 验收。

L126 另以私有接口读取本人赞同状态。iOS 阶段须验证登录、换号、离页、旧服务缺接口和其他设备变更后的重读；公开讨论数据不包含本人状态。

截至 2026-11-26，Windows 已通过 Flutter 共用层测试，并在 Android 35 AVD 实测核心阅读路径。iOS 构建、签名、真机、TestFlight 尚未验证，需在装有 Xcode 的 Mac 上完成。

L117 共用“我的”页面增加个人流、屏蔽名单与解除入口；需在 Mac 从本地快照实际提交恢复后，用隔离站和 iOS 模拟器验证登录、刷新、换号及撤下返回。Windows Flutter 和 Android 的回执不代表 iOS 已验。

L118 共用“我的”增加本人举报记录，仅显示处理进度及编号/楼层；Mac 应用隔离合成账号验证换号清理、撤下楼层和 iOS 界面。Windows 测试不代表 iOS 已验。

L119 举报处理通知为无楼层目标的站内通知；在 iOS 上需验证显示、已读及返回“我的举报”，不能将 Windows 或 Android 测试当作 iOS 回执。

## 获取同一份源码

Windows 日常工作目录 `D:\数学研究平台开发\community-web` 和 `community-mobile` 没有 Git 元数据；独立 Git 快照在 `D:\数学研究平台开发\community-local-baseline`，与原目录不会自动同步。它当前仅保存在本机，没有远端，也没有推送。Mac 开工前记录要交接的实际 commit，并从同一快照取代码；不要把根工作目录误当成该 commit 的检出。

在 Windows 工作区根目录核对并打包快照。只有在 `status` 显示 clean 后再生成 bundle；Git bundle 不会包含未提交修改。

```powershell
git -C .\community-local-baseline status --short --branch
git -C .\community-local-baseline rev-parse HEAD
git -C .\community-local-baseline bundle create "$env:TEMP\math-community.bundle" --all
```

确认传输方式适合项目文件后，把 bundle 复制到 Mac。在 Mac 上克隆：

```shell
git clone /path/to/math-community.bundle math-community
cd math-community
git rev-parse HEAD
```

需要核对 Android APK 等生成物时，单独从 Windows `community-mobile/app/build/` 取；它们不在 Git 快照中。服务器检出也独立，不是 Mac 源码来源。

## Mac 环境

- 安装 Flutter **3.50.1 stable** 与配套 Dart **3.14.0**、Xcode、Python **3.12** 和 uv。记录 `flutter --version`、`flutter doctor -v`、`xcodebuild -version` 与 `flutter devices`。
- 网站依赖按 `uv.lock` 恢复；App 依赖按 `pubspec.lock` 恢复。不要运行升级命令来“修复”锁文件。

## 网站演示

终端一：

```shell
cd community-web
uv sync --locked --python 3.12
export SITE_ENV=dev
export DEMO_FIXTURES=1
export SESSION_SECRET=dev-only-secret
export PUBLIC_ORIGIN=http://127.0.0.1:8000
export COMMUNITY_DB="${TMPDIR:-/tmp}/math-community-mac-demo.sqlite"
uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 8000
```

另开终端，在 `community-web/` 执行 `uv run --locked pytest -q`；健康检查为 `http://127.0.0.1:8000/health/live`。网站 W07 测试依赖快照内同级的 `open_problem_db/public_export/sample_public_export_v0.jsonl`，不要只拷贝网站子目录。

## Flutter / iOS 模拟器

终端二：

```shell
cd community-mobile/app
export FLUTTER_STORAGE_BASE_URL=https://storage.flutter-io.cn
export PUB_HOSTED_URL=https://pub.flutter-io.cn
flutter pub get --enforce-lockfile
flutter test --concurrency=1
flutter analyze
flutter build ios --simulator --dart-define=COMMUNITY_ORIGIN=http://127.0.0.1:8000
flutter devices
flutter run -d ios --dart-define=COMMUNITY_ORIGIN=http://127.0.0.1:8000
```

先用模拟器走新闻 `news-demo-01` → 讨论 102 第 3 楼 → 问题 Q-A → 来源 `source-01` → 返回原楼，并检查登录、资料、通知和发表证明的隔离演示流程。演示账号与密码见 `community-web/README.md`；它们只属于本地夹具。

实体 iPhone 联调时，网站需监听可被手机访问的 Mac 局域网接口，App 用 `--dart-define=COMMUNITY_ORIGIN=http://<Mac局域网IP>:8000`。同时核对 iOS 本地网络/HTTP 访问配置和防火墙；模拟器回环可用不代表实体设备网络已验收。不得将临时地址写进共享源码。

## 交接边界

- Windows 已证明 Dart 共用测试、Android debug 构建及 Android 35 AVD 阅读路径；这些不是 iOS 验收证据。
- iOS 任务 I01–I12（模拟器、Universal Links、系统认证、Keychain、附件、VoiceOver、签名/TestFlight）按 `community-design/research/iOS首版项目规划书.md` 分项记录实际设备、版本、操作和结果。
- 微信开发者工具/AppID、实体 Android 手机、Discourse/真实邮件凭据、正式域名与部署仍分别等待平台资源或负责人安排。

## 2026-11-26 举报恢复依赖交接

Flutter 举报恢复新增 `path_provider` 与 `crypto`，请与 `pubspec.lock` 一起恢复，先执行 `flutter pub get --enforce-lockfile`。iOS 的应用专用目录、强退恢复、隐私和真机行为尚未在 Mac/Xcode 实测；当前 Windows 的 Android 模拟器回执见 `../WINDOWS_WORKLOG_L39.md`。

明确注销后会尝试清除该服务和账号在本设备的待确认举报；旧版损坏且无法判断归属的记录保留并提示。请在 iOS 验证本地路径权限、清理失败提示、跨账号隔离以及注销回执不明确时保留记录；其他设备的本地数据不会同步删除。

## 2026-11-26 数学公式排版交接

共用代码新增 `flutter_math_fork` 0.7.4，依赖和传递依赖固定在 `pubspec.lock`，按上述 `flutter pub get --enforce-lockfile` 恢复。Android 35 模拟器已验证行内求和、矩阵、源码查看和非法公式回退；这不代表 iOS 已验收。Mac 请使用同一提交在 iOS 模拟器及真机检查行内/块级、宽公式局部滚动、点击与选择源码、非法公式、暗色模式和 VoiceOver；并比对网页 KaTeX 对常用表达式的支持差异。相关 Windows 回执见 `../WINDOWS_WORKLOG_L63.md`。

## 2026-11-27 证明与修订草稿交接

共用代码对证明、退回修订和讨论引用回复使用 `path_provider` 的应用专用目录，按服务和账号隔离，回复另按讨论与楼层隔离。发送前先保存待确认标识，注销时尝试清除当前账号记录；旧版来源不明的草稿需用户确认归属。数据不含令牌但未额外加密。Windows Android 模拟器的回执不能视为 iOS 实测。

请在 iOS 模拟器和实体机分别核验应用目录权限、后台和系统杀进程后的恢复、主动关闭后重新打开、账号及服务切换、失败返回保护、确认清除、注销清理与长正文。检查不同设备的沙盒和备份策略；卸载、清除数据、更换设备及断电后的持久性不作保证。真实身份仍需分别验收。

## 2026-11-27 账号操作与切换交接

共用代码增加资料、屏蔽、申诉及通知请求的账号与服务归属检查，以及进行中重复操作保护。Windows 下的自动化结果见 `../WINDOWS_WORKLOG_L79.md`；请在 iOS 模拟器和真机验证弱网时切换账号或服务、返回其他页面及重复点击，确认旧结果不会显示或跳转，仍需保留用户输入。这些不是 iOS 实测结果。

## 2026-11-27 公开个人页交接

讨论楼层和本人页新增公开个人资料入口，公开主题可进入首楼；路由支持恢复，返回时重新查询，切换服务后丢弃旧响应。Windows 下 Flutter 测试和 Android 35 模拟器走查见 `../WINDOWS_WORKLOG_L83.md`。请在 iOS 模拟器与实体机检查长昵称、大字号和 VoiceOver、资料错误重试、主题撤下后返回及进程恢复；Windows 模拟器结果不代表 iOS 已验收。

## 2026-11-27 登录退出回执交接

共用代码检查登录与退出回执，回执不完整时不替换或清除当前内存会话，退出结果可能仍需向服务器确认。请在 iOS 结合真实授权及弱网复验回执丢失、重试和换号；目前没有系统浏览器授权或 Keychain 会话持久化实现，Windows 自动化不能证明这些能力。详见 `../WINDOWS_WORKLOG_L87.md`。

## 2026-11-27 会话失效交接

共用 API 在当前已登录请求收到 401 时清除内存会话，页面隐藏私人列表并锁定证明、修订和回复草稿；原账号重登后可恢复。注销账号时密码错误的 401 不作会话撤销处理，旧会话的迟到错误不会清除新登录。请在 iOS 模拟器和真机复验会话撤销、并发错误、草稿恢复与账号切换；真实身份、授权刷新和 Keychain 仍未接入。Windows 测试结果见 `../WINDOWS_WORKLOG_L88.md`。

草稿读取期间发生会话失效时，共用讨论页会让原账号重新登录后重新读取，并丢弃旧读取结果。请在 iOS 复验慢存储、读到一半失效、换号及待确认回复去重；Windows 临时磁盘测试和隔离网站回执见 `../WINDOWS_WORKLOG_L89.md`。

## 2026-11-27 通知打开交接

共用页面检查同一通知的已读回执后才打开目标楼层；断网或回执无效时提示重试，并防止旧列表覆盖已确认的已读状态。请在 iOS 模拟器与真机复验弱网、重复点击、离页换号和撤下楼层；Windows 结果见 `../WINDOWS_WORKLOG_L90.md`，不是 iOS 实测。

## 2026-11-27 未提交举报草稿交接

未提交的举报原因及说明按服务、账号和楼层保存在应用专用目录，结果未确认的举报另行处理。用户可确认清除；保存失败时保留输入并提示，注销后尝试清除当前账号和服务的本机草稿。草稿不含令牌但未额外加密，不跨设备同步。Windows Android 35 模拟器已实测关闭窗口和强制停止后重新登录恢复；请在 iOS 模拟器和真机验证目录权限、备份、失效重登、存储失败、注销清理和弱网去重，详见 `../WINDOWS_WORKLOG_L91.md`。

## 2026-11-27 附件交接

网站合成服务提供公开楼层 PNG/PDF 附件描述和逐次公开状态核查。Flutter 已实现同源下载与图片预览；PDF 目前只有 Android 系统查看器适配，iOS 点击会提示无法打开，尚需在 Mac 实现并验证 iOS 文件权限、预览和返回行为。离线夹具只包含描述，附件二进制需要运行对应网站服务。Android 引用回复已能从系统文件选择器上传合成 PNG 到本机 `dev/test` 服务，iOS 不显示选图入口；Mac 阶段需实现并验证相同的取消、换号、大小限制、弱网重试、草稿恢复和权限行为。真实论坛、私有附件及正式上传尚未接入。详见 `../WINDOWS_WORKLOG_L97.md` 与 `../WINDOWS_WORKLOG_L107.md`。

## 2026-11-27 提交回执目标一致性

共用代码核对回复与退回修订的回执所属主题，异常时保留待确认草稿；请在 iOS 模拟器和真机复验回执丢失、错误主题、离页重登及恢复重试。Windows 测试及局限见 `../WINDOWS_WORKLOG_L100.md`。

待确认回复和修订现可在用户核对并明确确认后保留正文恢复编辑，不自动重新发表。请在 iOS 模拟器和真机复验弹窗、切换账号、离页、本机保存失败及重启恢复；详见 `../WINDOWS_WORKLOG_L101.md`。
