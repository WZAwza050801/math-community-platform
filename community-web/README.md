# 数学社区网站

[校园版开发与验收](docs/campus/README.md) · [74 项变更索引](docs/campus/changes.md) · [部署与恢复](ops/staging/README.md)

L168 支持查询本人楼层更正的当前回执，便于移动端在断网后确认结果；历史回执可区分待审、已公开和退回，源记录异常时保守标记不可用。无正文或其他账号信息泄露，见 `../community-mobile/WINDOWS_WORKLOG_L168.md`。

L167 网站作者可更正自己已公开的楼层并填写理由。按专题主帖/回复预审设置即时发布或等待站务；待审时原楼保持公开，站务可通过或退回，作者可在「我的楼层更正」查看状态和退回理由。每次发布保留旧版本并显示更正次数，重新核查引用和档案证据；具体权限、重复请求和限制见 `../community-mobile/WINDOWS_WORKLOG_L167.md`。旧演示后台须保存工作后重启升级。

L166 站内讨论楼层作为问题证据时，档案编辑需使用具体相对链接，例如 `/discussions/102#post-3`。新记录保存当时版本；来源变化、不可用或历史记录未保存版本时，关联总体核验不再视为有效，保留历史和原因提示。绝对讨论地址及未指定楼层的链接不能作为可核验楼层依据。旧后台须保存工作后重启并迁移；详见 `../community-mobile/WINDOWS_WORKLOG_L166.md`。

L165 新引用会记录原楼版本；再次读取时，若版本已变化或摘录不再属于原文，则隐藏旧摘录并保留可见原楼的链接。旧引用没有来源版本时不推测，隐藏摘录并提示查看原楼；原记录保存在数据库。需要重新启动服务并完成数据库迁移后才生效；详见 `../community-mobile/WINDOWS_WORKLOG_L165.md`。

> **L164 当前代码独立演示：**打开 `http://127.0.0.1:8995`；服务未启动时双击 `start-demo-8995.cmd` 并保持窗口打开。账号 `lin.an@campus.example`、密码 `fixture-password`，数据仅为本机合成演示。数据库 `%LOCALAPPDATA%\MathCommunityDemo\demo-8995.sqlite` 与 8996、8999 独立，不会自动同步；请勿输入真实个人或研究数据。浏览器 Cookie 按主机而非端口隔离，同一浏览器的其他 `127.0.0.1` 演示登录可能互相影响。详见 `../community-mobile/WINDOWS_WORKLOG_L164.md`。

L163 本人风评将申诉状态显示为中文：未提交、待复核、已维持原决定、已撤销原决定、已调整扣分；无法识别的值显示“状态待核对”。原 API 状态值、申诉入口及复核规则不变，验收见 `../community-mobile/WINDOWS_WORKLOG_L163.md`。

L161 网页申诉和使用浏览器会话的申诉 API 校验当前会话；换号或退出后保留可复制理由。同一处理决定已有申诉时，页面说明本次理由未另行提交，避免误认为补充理由已送达；旧后台先加载新模板时隐藏申诉表单。详见 `../community-mobile/WINDOWS_WORKLOG_L161.md`。

L160 网页屏蔽、解除及使用浏览器会话的对应 API 校验当前会话；换号后的旧按钮不会修改新账号的名单，屏蔽名单及操作响应禁止缓存。Bearer 调用和重复操作保持兼容。旧后台加载新模板时隐藏操作按钮，需保存工作后重启；详见 `../community-mobile/WINDOWS_WORKLOG_L160.md`。

L159 举报表单和使用浏览器会话的举报 API 需要当前会话校验；换号或退出后，错误页保留可复制的说明、原楼层和理由，不提供直接重试按钮，避免误以新账号提交。Bearer 调用及同一请求的去重保持兼容。旧后台如已读到新模板会隐藏举报表单，需保存工作后重启；详见 `../community-mobile/WINDOWS_WORKLOG_L159.md`。

L158 退回稿修订表单和使用浏览器会话的修订 API 需要当前会话校验；换号、退出或令牌失效后不会提交，错误页保留可复制正文。Bearer 方式不变，同一请求换会话重试不重复提交。旧服务加载新模板时隐藏修订表单并保留原稿供复制，需保存当前编辑内容后重启。详见 `../community-mobile/WINDOWS_WORKLOG_L158.md`。

L157 审核前在同一事务核对主题首楼仍待审、正文非空且作者匹配；正文缺失、撤下或不一致时禁止通过和退回，页面显示提示并隐藏操作按钮，需先由维护人员核对数据。旧服务可能先读到新模板，审核页面会提示重启。详见 `../community-mobile/WINDOWS_WORKLOG_L157.md`。

L156 主题审核页现在向站务显示待审正文、公式、作者、类型和待审附件链接，审核页面和附件不缓存；附件仅站务可读取且只在首楼待审时可用。审核表单和使用浏览器会话的审核接口校验当前会话，令牌方式继续支持；新问题提交提示改为“主题已提交”。运行中的旧服务需要保存工作后重启才能加载；旧进程若已读到新模板，会隐藏审核按钮并提示重启。详见 `../community-mobile/WINDOWS_WORKLOG_L156.md`。

L155 最新本机演示：打开 `http://localhost:8996`，服务未启动时双击 `start-demo-8996.cmd`。该演示使用独立合成数据库 `%LOCALAPPDATA%\MathCommunityDemo\demo-8996.sqlite`，不与 8999 同步；首页有一条标题以“演示”开头的合成新问题，专题与讨论页显示其类型。演示账号 `lin.an@campus.example`，密码 `fixture-password`，仅供本机测试。浏览器 Cookie 不按端口隔离，同一浏览器使用 `localhost:8996` 和 `localhost:8999` 的登录状态可能相互影响，可使用不同浏览器个人资料。详见 `../community-mobile/WINDOWS_WORKLOG_L155.md`。

L150 网站主题表单可选择普通讨论、证明尝试或新问题，也可暂不标注；本人发表、专题列表和公开讨论会显示已标注类型，旧记录不猜测。模板可能先于后台进程更新：旧服务检测不到类型保存能力时不显示选择框，并提示保存内容后重启。详见 `../community-mobile/WINDOWS_WORKLOG_L150.md`。

L149 主题接口支持可选 `topicKind`，旧主题保持未标注，分类不推断数学结论或自动创建档案。本人记录和公开讨论读模型提供同一字段；页面选择及展示尚待接入，旧进程需重启后才会加载新增字段。详见 `../community-mobile/WINDOWS_WORKLOG_L149.md` 和 `../community-mobile/contracts/README.md`。

L148 网站新主题表单的已有问题编号默认留空；需要关联档案时由发表者填写。提交校验失败会保留填写的编号和草稿。正在运行的旧版网站进程需在不影响用户数据时重启才会加载服务端变更；详见 `../community-mobile/WINDOWS_WORKLOG_L148.md`。

网页发表证明和引用回复使用当前会话的表单校验；页面打开后如更换账号或会话失效，提交会被拒绝并保留输入，可在页面提示后核对账号再提交。对应接口使用浏览器会话时需要 `X-CSRF-Token`，小程序和 App 的 Bearer 令牌调用方式不变。此项只覆盖发表及引用回复，不能代表所有写操作均已完成相同保护。开发进程需重启后才载入服务端变更；详见 `../community-mobile/WINDOWS_WORKLOG_L127.md`。

讨论楼层提供“赞同”和“取消赞同”两个明确操作，并在登录后显示当前账号上次读取时的赞同状态；重复发送同一操作不会重复计数，只影响当前账号。操作前重新核查专题、讨论和楼层公开状态；网页表单使用会话 CSRF，接口只接受布尔动作。升级网站进程后，先刷新旧讨论页面再操作；其他设备更改后需刷新重新读取。详见 `../community-mobile/WINDOWS_WORKLOG_L126.md`。


站务处理举报后，举报人会收到一条仅提示处理完成的站内通知；关闭和成立使用相同内容，不附带处罚细节或公开楼层目标。重复提交及并发处理不会重复通知。详见 `../community-mobile/WINDOWS_WORKLOG_L119.md`。

“我的举报”仅供举报人查询回执、楼层和处理中/已处理状态；不显示举报说明、处理理由或具体处罚，响应禁止缓存。详见 `../community-mobile/WINDOWS_WORKLOG_L118.md`。

讨论回复展示其引用的公开讨论、楼层及可用摘录；点击可返回原楼。若引用来源已经撤下或不可公开，刷新后显示不可用提示，不显示旧摘录。页面保持打开时的显示以最近一次读取为准；打开原楼时由服务端再次核验。
本地演示用合成数据。身份、审核和风评写在本机 SQLite，还没有接到 Discourse。

独立站务复核申诉时，可维持、撤销，或将原扣分调整为另一个负整数。调整只追加差额并保留原决定和复核理由，不自动解除原有发表限制；页面会说明调整也可能加重扣分。这是本机演示规则，正式处罚政策和论坛权限尚待确定。

新建的合成演示数据库在讨论 102 第 3 楼带一张合成图和一份合成 PDF。网页提供附件入口；每次读取附件时重新检查附件、楼层、讨论及专题的公开状态。已有演示数据库不会自动插入新样例；若要看样例，请按小程序 README 使用新的临时数据库，或选择此前未使用的演示端口。小程序图片预览及 PDF 下载并调用系统阅读器已在 Windows 微信开发者工具检查，真机仍待验；Flutter 图片和 Android PDF 已在 Android 模拟器验证，iOS PDF 待实现。

`SITE_ENV=dev/test` 的隔离演示允许已验证且可发表的账号在网页提交主题或引用回复时添加一张 PNG，文件和处理后图像均不超过 2 MB、4096×4096 及 800 万像素；静态图片会重新编码并移除元数据。上传后随正文一起进入相同审核流程，公开前不可读取；暂存 24 小时，失败可重试或取消。提交图片请仅使用合成或已授权数据。此实现使用本机 SQLite 存储，不提供 PDF 上传、私有附件、签名地址、真实论坛适配或移动端上传；`staging/production` 的上传入口关闭，不适合正式环境。开发进程需要重启才能载入变更。

## 启动

网站使用 Python 3.12 和 `uv.lock`。Windows 在工作区根目录执行 `. .\enter-community-env.ps1` 可选择共享 Flutter 与 Node 工具；Python 由 `uv` 选择。Mac 使用本机的 uv 与 Python 3.12。

2026-11-27 L128 的当前代码独立演示：访问 `http://localhost:8999`；服务未启动时双击本目录的 `start-demo-8999.cmd` 并保持启动窗口打开。数据库保存在 `%LOCALAPPDATA%\MathCommunityDemo\demo-8999.sqlite`，与其他端口的数据不会自动同步。浏览器 Cookie 不按端口隔离，在同一浏览器登录 `localhost:8999` 可能影响 `localhost:8998` 的登录状态；可使用不同浏览器或不同浏览器个人资料分别查看。只能输入合成或已授权测试数据。正在运行的服务不会随代码修改自动更新，需在合适时关闭启动窗口后重新启动。

也可双击 `start-demo.cmd` 启动 `http://127.0.0.1:8000`，或用 `start-demo-8997.cmd`、`start-demo-8998.cmd` 启动其他演示。端口冲突时入口会退出，不会停止原服务。网站只监听本机；自己打开的启动窗口可按 Ctrl+C 停止，数据仍保留。微信开发者工具开发版可在“我的 → 本机演示连接”切换端口；L120 已在工具界面实际验证切换到 8998，L128 没有擅自更改当前工具状态。

```shell
uv sync --locked --python 3.12
uv run python -m site_app.export_contract
uv run uvicorn site_app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。健康检查是 `/health/live`。

测试：

```shell
uv run --locked pytest -q
```

网站测试的 W07 用例读取同级目录 `open_problem_db/public_export/sample_public_export_v0.jsonl`。独立检出或打包网站时需同时提供该公开试样，或先调整该测试的输入管理。

公开档案批次（W08）：

```shell
uv run python -m site_app.archive.importer dry-run path\to\batch.json
uv run python -m site_app.archive.importer apply path\to\batch.json
uv run python -m site_app.archive.importer rollback batch-a
```

生产环境必须 `SITE_ENV=production`、`DEMO_FIXTURES=0`，并提供至少 24 位的 `SESSION_SECRET`。否则进程拒绝启动。

## 演示账号

口令都是 `fixture-password`。

| 邮箱 | 用途 |
| --- | --- |
| lin.an@campus.example | 已验证，可发证明 |
| qiao.bei@outside.example | 已验证校外用户 |
| wei.wei@campus.example | 未验证，不能发帖 |
| s1@campus.example / s2@campus.example | 两位站务，申诉必须换人 |
| e@campus.example | 新闻编辑 |
| r@campus.example | 档案编辑，含总体核验 |

新注册只接受 `@campus.example` 和 `@outside.example`。验证码写在 `GET /api/v1/demo/mailbox`，这个地址在生产环境不存在。

## 第一条阅读路径

首页新闻「学院简讯：数论讨论进入第三楼」→ 讨论 102 第 3 楼 → 问题 Q-A → 来源 source-01 → 返回第 3 楼。

合成演示数据的十大热帖统计时点固定为 `2026-11-24T08:00:00Z`，初始顺序是 102、101、103、104、105、106、107、108、109、110。新活动保存实际 UTC 时间，关注和收藏动态按实际时间显示；仅计算有固定统计时点的演示榜单时，将已发生的后续活动按统计时点计入，未发生的未来活动不计入。排行榜使用当前互动计数，是演示口径，不是历史时点的真实快照。

## 还没接上的部分

Discourse、真实邮件、微信 AppID、Mac / Xcode、实体设备验收和商店发布都还没有。Windows 共用 Flutter 3.50.1 位于 `C:\DevToolchain\Flutter`，配套 Dart 为 3.14.0；Android SDK 位于 `%LOCALAPPDATA%\Android\Sdk`。最新 Android 35 模拟器 APK 在 `../community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`，使用 `10.0.2.2:8000` 作为 API origin；构建产物不纳入本地 Git 快照。Mac 步骤见 `../community-mobile/app/MAC_HANDOFF.md`，验收状态见 `../community-mobile/ACCEPTANCE.md`。

L85 统一检查讨论及其所属专题的公开状态：公开个人页、关注动态和引用页不再展示隐藏主题；新闻及问题关联不再链接已撤下的楼层。本人记录仍保留自己的内容，但隐藏不可见讨论的标题；公开个人页及引用页禁止缓存。隔离数据验收及限制见 `../community-mobile/WINDOWS_WORKLOG_L85.md`。真实论坛的状态同步、跨服务缓存和撤下操作仍需单独验收；新闻正文等作者自由文本不会自动改写。

L99 进一步检查创建引用回复时的来源权限：来源专题或讨论不公开、讨论或楼层已撤下时不能新建引用；公开跨讨论引用仍可使用，同一请求可安全重试。记录和隔离测试见 `../community-mobile/WINDOWS_WORKLOG_L99.md`。

L100 为回复、修订、主题审核、申诉复核及问题事件的重复请求核对目标：同一账号、操作、标识和内容若指向不同对象，返回 `409 intent_conflict`，不会伪报第二个对象操作成功；原目标的历史回执仍可重试。详见 `../community-mobile/WINDOWS_WORKLOG_L100.md`。

L102 在档案编辑页提供“关联公开讨论”：档案编辑可将已有问题编号关联到公开讨论的指定楼层，原有关联保留；重复关联不新增记录，同一讨论已有不同楼层时需人工核对。系统记录编辑者和时间，公开状态变化时隐藏不可见楼层；关联不会自动核验或改变数学问题状态。此入口只使用当前本地数据，真实论坛与正式编目仍需单独接入。详见 `../community-mobile/WINDOWS_WORKLOG_L102.md`。

L103 为错误关联增加撤回、恢复和楼层更正：档案编辑必须填写原因，先撤回后才能更正楼层并恢复；处理人、时间、原楼层及新楼层记录在编辑历史中。版本冲突和重复提交不覆盖较新的操作，恢复时重新核验楼层公开状态；关联变更不改变数学证据或总体结论。详见 `../community-mobile/WINDOWS_WORKLOG_L103.md`。
## 讨论公式的本地显示

开放问题列表和详情使用独立阅读样式；详情页使用本地 KaTeX 显示陈述及假设中的 `$...$`、`$$...$$`、`\(...\)` 与 `\[...\]`，提供“查看陈述源码”。`\R` 与 `\RR` 按实数集渲染；`\S` 可能是不同论文各自定义的命令，暂保留源码而不猜测。未知命令、超限、无 JavaScript 或排版失败时保留原文；超过单页渲染预算时提示。此功能仅覆盖网页开放问题，其他端尚需单独适配与验收；正式研究库未被修改。

网页讨论页使用内置 KaTeX 0.19.1 显示服务端识别出的 `\(行内公式\)` 和 `$$块级公式$$`，无需访问 CDN。可以按“查看源码”展开原文；无法排版或 JavaScript 不可用时保留源码。代码和金额按字面显示。排版器关闭可信输入命令并限制展开与尺寸；第三方许可证见 `site_app/static/vendor/katex/LICENSE`。

发表、引用回复和退回修订页可点击“预览正文”，使用与讨论页相同的解析和排版。预览只发送到当前网站进程，不保存或发表，响应禁止缓存；目前单次支持不超过 5 万字符。编辑后旧预览失效，失败不清空输入。若本地网站仍是旧进程，重启后才能使用预览。论坛同引擎验证、附件权限和小程序/Flutter 实际数学排版仍待实现或实测。
# L147 主题发表入口

专题和账号入口用于发表主题，支持先提出尚未编目的新问题、分享证明或展开讨论；关联已有问题编号可留空。先发主题不会自动产生问题档案，编辑完成编目后再人工关联原讨论。表单与隔离数据测试见 `../community-mobile/WINDOWS_WORKLOG_L147.md`；主题类型尚未作为独立字段保存。
## 数学新闻每日收录

新闻页按北京时间的归档日期浏览，支持今天、本周、本月和指定日期，也可以只看编辑选编或自动收录预印本。详情单列原文日期和本站实际发布时间。编辑可以在 `/staff/news` 查找、修改、发布和撤下稿件。

每日默认目标为 20 条公开记录。采集优先选当天的数学预印本，在同一天轮换学科。当天候选较少时，从此前七天选取仍未收录的论文。条目展示原始标题、作者、学科和 arXiv 链接。去重使用去掉版本号的 arXiv 编号，编辑已处理的稿件保留原有状态。官方订阅线索由编辑核对后发布。[arXiv API 手册](https://info.arxiv.org/help/api/user-manual.html) · [使用条款与请求频率](https://info.arxiv.org/help/api/tou.html)

从 `community-web` 运行，`--db` 指向与网站 `COMMUNITY_DB` 一致的 SQLite 文件。

```powershell
uv run --locked python -m site_app.news_feed --db var/news-demo.sqlite --cache var/arxiv-news --start 2026-11-01 --end 2026-11-28 --review-feeds
uv run --locked python -m site_app.news_feed --db var/news-demo.sqlite --cache var/arxiv-news --watch
```

第一条命令补齐指定的历史日期，并把官方订阅中的匹配线索写入草稿。第二条命令保持运行，在北京时间每天 08:00 收录当日一期，来源不可用或候选不足时在约 30 分钟后重试。初次启动立即运行一轮，机器停机错过的日期可用第一条命令回填。日志记录每日条数、草稿数、来源失败和下次运行时间。
