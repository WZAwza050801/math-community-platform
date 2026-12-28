# Mathesis · 微信小程序 · 朋友接手指南

[开发总入口](../DEVELOPMENT.md) · [原任务与验收](../../community-design/research/微信小程序首版项目规划书.md) · [跨端验收场景](../../community-design/research/移动端共用技术与验收手册.md)

朋友负责 `community-mobile/miniprogram/` 的页面、交互和测试。沿用现有原生小程序及网页视觉风格。接口缺口交给网站负责人，Flutter 由 App 负责人维护。首次接手建议只做 **M04 → M07 → M08**，交付一条可在开发者工具重现的阅读路线。

[下载离线交接页](../Mathesis-Wechat-Handoff.html?raw=1) · 保存为 HTML 后用浏览器打开，可检索并复制 16 项提示词。

## 第一天先跑通

1. 安装 Git、Node.js 22 和[微信开发者工具](https://developers.weixin.qq.com/miniprogram/dev/devtools/download.html)。编辑器用 VS Code 或自选。先读 [README](README.md) 与 [共享接口](../contracts/README.md)。只跑下列逻辑测试无需 AppID、数据库或服务器权限。
2. 获取[仓库](https://github.com/WZAwza050801/math-community-platform)的当前开发基线，开独立分支。新接手时从准备存放仓库的目录运行以下命令。已有工作副本时在仓库根目录从 git switch 一行开始，先确认现有分支和未提交修改。

```sh
git clone https://github.com/WZAwza050801/math-community-platform.git
cd math-community-platform
git switch -c feature/mini-m04
cd community-mobile/miniprogram
node --version
node --test test/project_structure.test.js test/problem_math.test.js test/problem_pagination.test.js test/auth_session.test.js test/dev_environment.test.js test/published_catalog.test.js
```

3. 要点击完整页面，再准备 Python 3.12、uv 和项目自带的合成数据。在新的 PowerShell 窗口从仓库根目录启动隔离站，保持窗口打开。以下命令使用临时数据库并且只监听本机。

```powershell
Set-Location .\community-web
uv sync --locked --python 3.12
$env:SITE_ENV = 'dev'
$env:DEMO_FIXTURES = '1'
$env:COMMUNITY_DB = Join-Path $env:TEMP ("mathesis-mini-" + [guid]::NewGuid().ToString("N") + ".sqlite")
uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 8000
```

4. 在微信开发者工具导入含 `project.config.json` 的 `community-mobile/miniprogram`，保留游客配置并编译。检查 `app.js` 中的 `apiBase` 和“我的 → 本机演示连接”，确保开发工具指向 `127.0.0.1:8000`。合成数据路线为新闻 → 讨论 102 第 3 楼 → Q-A → 来源 → 返回原楼。看不到内容时先查端口、开发环境和服务日志。
5. 真机使用手机能访问的获批 HTTPS 域名，恢复域名校验。手机上的 `127.0.0.1` 指向手机自身。微信身份、体验版和正式发布分别核验 AppID、成员权限、域名与服务器配置。不要提交 `project.private.config.json`、密钥、个人数据或数据库。

## 配合方式

- 已有页面包括新闻、社区、题目、搜索、本人页、投稿及更正。先复现问题，再改对应页面、`utils/` 与 `test/`。Node 测试验证逻辑，编译和真机各自留证。
- 先在游客模式做 M04 和 M07。M08 需 C03 的授权样例，M09 等 C04 身份契约，M10 等 C05 写入回执，M14 与 M15 分别等 C06 和 C07。MX1–MX4 可先制作脱敏样例，联调前分别核对 CX1–CX4。
- 将每项改动作为独立审阅单元。交付编号、改动路径、命令、截图和未验项目。接口问题附请求方法、路径、脱敏响应与预期字段。例如“M04 · 搜索数论 → 翻页 → 打开讨论 → 返回第二页 · 工具版本与结果 · 手机待验”。

若对主仓库没有写入权限，先在 GitHub 建立 Fork，克隆时使用自己副本的地址。完成 M04 后，在仓库根目录用 `git status --short` 和 `git diff` 检查实际改动，只暂存本次修改的页面、工具函数和测试。完成提交后运行 `git push -u origin feature/mini-m04`，向 `WZAwza050801/math-community-platform` 的 `main` 发起 Pull Request。附上复现步骤、测试摘要和脱敏录屏，勿附私有配置或真实数据。

## 选一项开始

复制整段给开发者或 Codex。前置编号用于核对依赖，带 X 的项目是建议扩展，尚未列入原进度表。

| 编号 | 待办 | 前置任务 |
| --- | --- | --- |
| [M04](#m04) | 浏览专题、检索和翻页 | M02 |
| [M07](#m07) | 第一次可点击走查 | M03、M04、M05、M06 |
| [M08](#m08) | 接真实公开数据与撤下控制 | M07、C03 |
| [M09](#m09) | 微信登录、绑定和换号 | M02、C04 |
| [M10](#m10) | 发表证明尝试与新问题 | M08、M09、C05 |
| [M12](#m12) | 公式与图片/PDF 真机预览 | M08、M10 |
| [M14](#m14) | 举报、屏蔽和独立申诉 | M11、M13、C06 |
| [M15](#m15) | 隐私声明、解除绑定与账号注销 | M13、C07 |
| [M17](#m17) | 弱网、无障碍和版本兼容 | M11、M12、M14、M15、M16、C08 |
| [M18](#m18) | 体验版学院成员走查 | M17 |
| [M19](#m19) | 提交审核并按窗口发布 | M18 |
| [M20](#m20) | 首周复查与维护交接 | M19 |
| [MX1](#mx1) | 校园题库与题目档案（建议扩展） | M04、M08、CX1 |
| [MX2](#mx2) | 题目分享、名片与扫码入组（建议扩展） | M09、CX2 |
| [MX3](#mx3) | 好友与私信（建议扩展） | M09、CX3 |
| [MX4](#mx4) | 研究空间与白板入口（建议扩展） | MX2、CX4 |

<a id="m04"></a>

### M04 · 浏览专题、检索和翻页

```text
请接手 Mathesis 的 M04「浏览专题、检索和翻页」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M02 的实际交付和当前实现。
检查 pages/community/、pages/search/、pages/problems/index.js。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、开发者工具的网络面板、两页以上测试数据。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
先复现专题的跨页返回。搜“数论”，连续触底，切换专题后再让首个请求返回。按查询和专题隔离游标、加载状态与首条可见 ID，补分页和乱序回归。

【验收标准】
- 键盘确认与按钮一致，同一游标只请求一次。第二页进入楼层再返回时保留词条和位置。旧结果不覆盖新专题，空页有返回入口。
- 搜索“数论”后切专题，迟到的旧结果被丢弃。空专题提供返回。选帖子生成对应楼层/主题路径。

【验证和交付】
在小程序目录执行 node --test test/search_page.test.js test/problem_pagination.test.js test/community_index.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m07"></a>

### M07 · 第一次可点击走查

```text
请接手 Mathesis 的 M07「第一次可点击走查」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M03、M04、M05、M06 的实际交付和当前实现。
检查 app.json、pages/news/、pages/community/、pages/discussion/。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、工具内置模拟器、合成站、录屏或截图工具。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
沿新闻和热帖两条路径实走 T01–T03，覆盖窄屏、宽屏、加载中、空列表、503 后重试与返回。先记录断点，再最小修补并复测。

【验收标准】
- 新用户能从两处进入目标内容并返回原位。错误后无需重启即可重试，不会重复加载。为每条路线提交首屏、目标和恢复截图，缺真机单列。
- 两条入口都到同一楼层。来源返回仍是 102/3，弱网重试成功。只有 Node 测试时标记工具走查待实测。

【验证和交付】
在小程序目录执行 node --test test/project_structure.test.js test/news_home_lifecycle.test.js test/read_lifecycle.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m08"></a>

### M08 · 接真实公开数据与撤下控制

```text
请接手 Mathesis 的 M08「接真实公开数据与撤下控制」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M07、C03 的实际交付和当前实现。
检查 app.js、utils/net.js、utils/client.js、utils/read_lifecycle.js、pages/problems/。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、授权的 HTTPS 测试服务、开发者工具 Network 面板、合成撤下样本。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
先对照 C03 核实公开范围，接入分页、限频和错误状态。模拟列表打开后正文被撤下、链接失效、登录者失权，再返回前台并重新打开。保留开发环境隔离。

【验收标准】
- 每次打开都按最新权限显示。撤下后不再保留正文、公式、附件或分享摘要。429 有稍后重试提示，旧服务不伪造数据。正式环境无样例回退。
- 体验环境打开真实新闻、问题、楼层。撤下再回来时清空预览。论坛停用时新闻仍可读。

【验证和交付】
在小程序目录执行 node --test test/read_lifecycle.test.js test/server_isolation.test.js test/content_links.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m09"></a>

### M09 · 微信登录、绑定和换号

```text
请接手 Mathesis 的 M09「微信登录、绑定和换号」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M02、C04 的实际交付和当前实现。
检查 pages/auth/、pages/me/、utils/client.js、utils/net.js。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、获授权的测试 AppID、C04 测试服务、两个测试账号。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
保留现有邮箱入口。先用模拟返回做取消、短码失效和绑定冲突，再让 wx.login 的短码仅交服务端换取平台会话。首次绑定核验已有账号，明确展示绑定对象并允许取消。

【验收标准】
- 同一账号在网站和小程序身份一致。换号不沿用前一账号的个人数据，旧请求不能覆盖新会话。未配置时说明暂不可用。客户端和日志中没有 AppSecret 或会话明文。
- 网页已有用户绑定后 UID 一致。第二账号无法接管绑定。在现有校园网络范围内，按服务端规则验证不同邮箱的投稿权限。取消登录回原楼。

【验证和交付】
在小程序目录执行 node --test test/auth_session.test.js test/me_session.test.js test/server_isolation.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m10"></a>

### M10 · 发表证明尝试与新问题

```text
请接手 Mathesis 的 M10「发表证明尝试与新问题」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M08、M09、C05 的实际交付和当前实现。
检查 pages/composer/、pages/discussion/、pages/me/。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、开发者工具断网模拟、已验证测试号、支持回执的隔离站。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
从专题和题目分别发起“证明尝试”“新问题”。核对预填来源、公式预览、引用和草稿。模拟服务已收稿但客户端超时，使用原请求标识先查回执，仅确认未收才原样重试。

【验收标准】
- 返回原专题可找回草稿。两次点击只产生一条记录，作者归属正确，本人看到待审或已发表状态。未获批准的正文对另一个账号不可读。
- 发送后超时再试只有一个待审项。退回理由可见，改稿后原线程继续。无档案编号也能提交新问题。

【验证和交付】
在小程序目录执行 node --test test/composer_preview.test.js test/submission_recovery.test.js test/intent_target_recovery.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m12"></a>

### M12 · 公式与图片/PDF 真机预览

```text
请接手 Mathesis 的 M12「公式与图片/PDF 真机预览」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M08、M10 的实际交付和当前实现。
检查 utils/problem_math.js、utils/math_render.js、utils/attachments.js、pages/discussion/。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、iPhone 和安卓真机、授权图片及 PDF 测试文件。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
在两种手机试读行内公式、宽矩阵、无效 LaTeX 和图集。预览 PDF 后回到原楼。再测下载中离开、403 和系统无法预览，检查临时文件清理。

【验收标准】
- 长公式在块内可横滑，坏公式能看原文，不撑宽全文。附件可关闭并返回原楼。失权后不能从缓存重新打开，失败有可理解的提示。
- iPhone 和 Android 微信分别能预览授权附件。拒绝选取不丢草稿，过期链接不泄露，宽公式只在自身滚动。

【验证和交付】
在小程序目录执行 node --test test/problem_math.test.js test/formula_render.test.js test/discussion_attachments.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m14"></a>

### M14 · 举报、屏蔽和独立申诉

```text
请接手 Mathesis 的 M14「举报、屏蔽和独立申诉」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M11、M13、C06 的实际交付和当前实现。
检查 pages/report/、pages/me/、pages/discussion/。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、隔离站的两名会员和两个不同站务角色。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
分别验证举报某楼、屏蔽作者、解除屏蔽、查看本人处理进度与独立申诉。让服务端按 C06 限制审核人，客户端处理无权、重复与未知状态。

【验收标准】
- 两种操作文案和效果明确。其他会员看不到举报材料，原经办人不能复核自己的决定。重复操作只有一份回执，申诉结果可在本人页找到。
- T08 通过。尝试读取别人风评只收到无权响应。重复申诉无重复待办。

【验证和交付】
在小程序目录执行 node --test test/me_reports.test.js test/me_safety.test.js test/report_recovery.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m15"></a>

### M15 · 隐私声明、解除绑定与账号注销

```text
请接手 Mathesis 的 M15「隐私声明、解除绑定与账号注销」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M13、C07 的实际交付和当前实现。
检查 pages/me/、pages/auth/、utils/client.js。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、开发者工具存储面板、C07 隔离服务、一次性测试账号及第二台设备。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
梳理实际收集的数据和用途，在调用相应能力时说明。区分本机退出、解除微信绑定、注销社区账号，显示影响范围、取消入口和服务端确认状态。只在测试账号上验证。

【验收标准】
- 取消不改变账号。解除绑定后保留社区账号，注销完成后其他设备不能继续请求私有内容。本机只移除对应账号的私有缓存与草稿，拒绝权限仍可读公开内容。
- 拒绝可选授权还能阅读/提交纯文本。解绑不删社区账号。注销后旧会话不能发帖。

【验证和交付】
在小程序目录执行 node --test test/report_closure_cleanup.test.js test/me_session.test.js test/server_isolation.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m17"></a>

### M17 · 弱网、无障碍和版本兼容

```text
请接手 Mathesis 的 M17「弱网、无障碍和版本兼容」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M11、M12、M14、M15、M16、C08 的实际交付和当前实现。
检查 app.wxss、utils/dev_environment.js、pages/。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、两种系统真机、VoiceOver、TalkBack 或系统读屏、弱网模拟。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
依照移动端共用手册逐项运行 T01–T12。覆盖两档字号、键盘顶起、胶囊遮挡、后台恢复、弱网、旧版响应与一次超时重试。记录设备与微信版本、实际耗时和失败步骤。

【验收标准】
- 读屏能找到返回、提交和错误提示。最大测试字号下主操作可达。断线恢复不重复写入。交付逐设备结果矩阵，把没跑的场景标为未测。
- 两个微信宿主系统分别可达发送/申诉/查看来源。无崩溃或隐私泄漏，退回旧服务有可理解提示。

【验证和交付】
在小程序目录执行 node --test test/dev_environment.test.js test/me_weak_network.test.js test/read_lifecycle.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m18"></a>

### M18 · 体验版学院成员走查

```text
请接手 Mathesis 的 M18「体验版学院成员走查」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M17 的实际交付和当前实现。
检查 project.config.json、app.js、app.json。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、正式 AppID、获授权的微信后台与体验成员、合法测试域名、两台真机。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
核对域名、隐私配置、内容批次和回退版本，关闭调试豁免。先交检查单。仅获负责人明确授权后上传体验版并邀请指定测试者，双机走登录、下载、转发、审核结果查看。

【验收标准】
- 两位体验成员可在允许的校园网内打开同一版本。受限内容对无权用户不可见。记录版本、双端结果、问题负责人和回退办法。缺 AppID 列阻塞，不能用游客版替代。
- 学院测试者从分享读题、绑定、发一条证明并收到审核结果。演示、体验与正式环境清楚可区分。

【验证和交付】
在小程序目录执行 node --test test/project_structure.test.js test/dev_environment.test.js test/share_routes.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m19"></a>

### M19 · 提交审核并按窗口发布

```text
请接手 Mathesis 的 M19「提交审核并按窗口发布」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M18 的实际交付和当前实现。
检查 project.config.json、app.json、体验版验收记录。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、微信公众平台管理员权限、M18 回执、批准的发布窗口。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
整理主体、类目、隐私材料、内容许可、审核操作路径、版本及应急联系人。核实审核人员能访问批准的测试数据，保持校内限制。仅在另获明确授权后提交或发布。

【验收标准】
- 材料可逐项追溯到体验版。将待提交、审核中、已通过、已发布分开记录。准备暂停和回退演练，获准上线后才做线上只读冒烟并附结果。
- 以真实平台结果和正式版本码核对。在批准的校园范围内核验公开阅读与验邮后的投稿权限。仍在审核时仅记录提交结果。

【验证和交付】
在小程序目录执行 node --test test/project_structure.test.js test/share_routes.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="m20"></a>

### M20 · 首周复查与维护交接

```text
请接手 Mathesis 的 M20「首周复查与维护交接」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M19 的实际交付和当前实现。
检查 M19 版本记录、问题跟踪表。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、微信后台版本统计、脱敏服务错误摘要、反馈登记表。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
按发布后七天和设备版本汇总登录失败、分享无法打开、来源撤下、域名错误和申诉等待。逐项列重现步骤、受影响人数或样本、修复人、期限及验证方法。

【验收标准】
- 输出七日值班表和遗留问题清单。严重问题有暂停条件和联系路径，每个缺陷能定位到版本与复测证据。无真实数据标记未采集。
- 有起止时间、样本量和复现路径。两位站务能交接申诉职责，未发生的事件明确记零。

【验证和交付】
在小程序目录执行 node --test test/share_routes.test.js test/me_weak_network.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="mx1"></a>

### MX1 · 校园题库与题目档案（建议扩展）

```text
请接手 Mathesis 的 MX1「校园题库与题目档案」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M04、M08、CX1 的实际交付和当前实现。
检查 pages/problems/、pages/published/、utils/problem_math.js、utils/published_catalog.js。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、CX1 对照表、脱敏题例。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
先用已授权题例实现校园题库搜索、分页和详情。按题号显示题面、符号与定义、来源、审校状态、反馈入口，区分公开档案和校园待审记录。

【验收标准】
- 按题名或题号能找到同一题，公式在窄屏可读。缺失来源明确标注待补。总数来自当前权限下的接口，不能把 1090 写死或将待审标为已批准。

【验证和交付】
在小程序目录执行 node --test test/problem_math.test.js test/problem_pagination.test.js test/published_catalog.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="mx2"></a>

### MX2 · 题目分享、名片与扫码入组（建议扩展）

```text
请接手 Mathesis 的 MX2「题目分享、名片与扫码入组」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M09、CX2 的实际交付和当前实现。
检查 utils/content_links.js、pages/problems/、pages/user/、app.json。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、CX2 分享契约、开发者工具分享模拟及两台已授权手机。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
盘点已有 onShareAppMessage。补题目卡片、可公开的学术名片及空间邀请码的打开流程，先解析服务端签发的标识，再登录和复核权限。扫码入群前明确展示空间与确认按钮。

【验收标准】
- 好友可从冷启动或已打开的小程序进入正确目标。撤销、过期和拒绝加入均有清楚反馈。分享卡不含私密资料、正文草稿或登录凭据。

【验证和交付】
在小程序目录执行 node --test test/share_routes.test.js test/content_links.test.js test/public_profile.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="mx3"></a>

### MX3 · 好友与私信（建议扩展）

```text
请接手 Mathesis 的 MX3「好友与私信」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 M09、CX3 的实际交付和当前实现。
检查 app.json、pages/user/、pages/me/、utils/client.js。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、CX3 消息契约、两名测试用户、两台真机。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
在现有主页增加申请好友、接受或拒绝，再做会话列表、单聊、未读和消息重试。服务支持时接实时通道，切回前台按游标补收，按消息 ID 去重。

【验收标准】
- 甲乙确认好友后能互发并读到一条公式消息。重复推送只显示一次，断线再进能补齐。拒绝、屏蔽、退出或换号后按服务权限清掉不该显示的内容。

【验证和交付】
在小程序目录执行 node --test test/public_profile.test.js test/notice_open.test.js test/server_isolation.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```

<a id="mx4"></a>

### MX4 · 研究空间与白板入口（建议扩展）

```text
请接手 Mathesis 的 MX4「研究空间与白板入口」。在 community-mobile/miniprogram 工作，先读所在目录的 README，核对 MX2、CX4 的实际交付和当前实现。
检查 app.json、pages/me/、utils/read_lifecycle.js。

【工具和测试条件】
Git、Node.js 22、微信开发者工具、CX4 空间契约、两台真机、成员与非成员测试号。

【开发步骤】
遵循现有原生 JS、WXML、WXSS 和视觉样式。接口缺失先写合成样例及字段清单，交由接口负责人确认。
优先做空间列表、任务、提及通知和白板入口。若仅有网页协作能力，确认平台允许的跳转方式，提供受控网页入口或复制链接并明确提示。完整编辑另行评估。

【验收标准】
- 成员可从通知回到指定任务或空间，非成员看不到白板缩略图。权限撤销时重新校验并关闭内容。分别标记网页打开、只读预览与原生实时编辑的实测范围。

【验证和交付】
在小程序目录执行 node --test test/notice_open.test.js test/read_lifecycle.test.js test/content_links.test.js，再按以上情景实测。
交付改动或检查记录、复现步骤、实测环境与结果、未验证项和下一步。缺条件先完成可验证部分，禁止把模拟结果写成真机通过。未经授权不对外发送、上传、部署或发布。
```
