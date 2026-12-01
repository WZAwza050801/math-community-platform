# 网页迭代任务回执：L184

执行依据：`C:/Users/31168/.codex/visualizations/2026/11/28/01a221e4-394c-73d1-ad7f-a3b8a4b8c4de/CC98-web-iteration-plan.md`。用户要求先开发其他部分，编辑器保留至 W3。验收使用隔离合成数据及单独注明的真实数据副本；L184-AY 重启时曾误打开默认本地库并执行初始化，具体影响不能确认，详见该卡事故记录。未操作正式库或其他会话的预览。

执行顺序：按用户最新要求先推进其他部分，写作编辑器暂缓；阅读、导航、收藏、通知和站务等已有若干阶段回执。L184-AJ/AK 的裸链接及小程序读取已补验，完整编辑器、真实设备和 App 兼容仍未验收，不可据此部署。L169 App 原工程继续暂停。

### A0 候选详情迟到核权保护（L184-FD，2026-11-30，部分完成）
- 模拟跨标签通知和后台定时器不可用时，旧审校者的成功核权响应在换号后迟到可使候选标题重新显示；现显示前再次核验当前会话角色与校园资格。v53 副本两种宽度的延迟响应复测通过，相关专项 **41 passed**。网络检查之间仍有并发变化窗口，已交付浏览器的数据不能收回；实际服务、真实账号和设备未验。[记录](docs/tuesday-demo/research-page-guard-record.md)

### A0 网页候选详情跨标签保护（L184-FB/FC，2026-11-30，部分完成）
- v53 独立副本实测普通成员重新请求为 404，但审校者先前打开的候选页换号后仍显示旧标题；为实验角色保护下的候选详情增加失焦遮盖、跨标签变更通知和重新核权，双宽度复测隐藏、恢复及离线失败遮盖。相关测试 **41 passed**；网页全量 **1092 passed / 1 skipped** 在修复期间运行，是混合版本，不能作为最终全量基线。其他页面、无 JS、慢响应及真实设备未验，活动服务未更新。[记录](docs/tuesday-demo/research-page-guard-record.md)

### A0/A2 网页同标签换号核验（L184-FA，2026-11-30，部分完成）
- v53 独立副本中，Chrome 1100/390px 从审校账号退出并在同一标签登录普通成员；一个候选的直链、API 和历史返回为 404，历史页面未显示先前题目标题。测试仅检查一个对象和标题，不代表全部字段或其他浏览器通过；活动服务未更新。[记录](docs/tuesday-demo/same-tab-record.md)

### A0 原型实验公开接口保护核验（L184-EC，2026-11-30，部分完成）

- 默认关闭的实验公开读取、发布和撤下路由每次在同一数据库事务核对版本及四张历史表的触发器，缺失、关闭、被替换、附加恒假条件或只覆盖指定列时返回 503。PostgreSQL `ROW EXCLUSIVE NOWAIT` 锁阻止请求已核验后并发停用触发器；排他锁存在时请求快速失败。合成实测最初的 `ACCESS SHARE` 不能阻止停用，已修正。
- 本机 PostgreSQL 17.12 隔离接口、迁移及备份恢复 **3 passed**；随后补纯 SELECT、MAINTAIN、INSERT 角色测试并单独重跑实际接口 **1 passed**。原型全量 **311 passed / 6 skipped**、两条依赖弃用提示；全量的 PostgreSQL 专项跳过，角色新增用例在全量收集后另测。30 次本机热连接样本，检查由 6 条 SQL、中位 4.773 ms 改为 2 条 SQL（含锁）、中位 1.442 ms；并非相同行为的纯速度对照。[记录](docs/tuesday-demo/public-guard-record.md)。
- 纯 SELECT 数据库角色无法取得该锁，不能为通过检查而草率授予 INSERT；MAINTAIN 也有额外能力，正式角色需另行设计。事务锁无法阻止数据库所有者并发替换触发器函数，已用回滚事务实测；当前单一数据库角色、真实身份、对象权限、正式部署及在途撤下仍未解决。隔离进程已停止，活动服务未更新；编辑器仍暂缓。

### A0/A1 原型历史保护与规模基线（L184-EB，2026-11-30，部分完成）

- 对独立原型增加 `0011_public_append_only` 实验迁移：PostgreSQL 的卡片版本、审校绑定、公开修订和撤下审计通过 ALWAYS 语句触发器拒绝更新、删除及 TRUNCATE；公开指针仍可切换。SQLite 设逐行触发器；非空数据时拒绝移除保护，迁移命令核查当前保护定义。默认关闭的实验路由未接入社区站点。
- 隔离 SQLite/PostgreSQL 迁移、发布/撤下、角色及备份恢复组合 **35 passed**；最终 PostgreSQL 角色防改复测 **1 passed**。原型全量 **310 passed / 6 skipped**，金标准 30/30；全量中 PostgreSQL 按环境跳过，以上专项单独实测。本机合成数据库 100/1,000/10,000 条热缓存搜索中位 6.83/45.49/446.85 ms，抽取 10 条 5.90/45.56/417.14 ms；不含 HTTP、并发或真实内容。[证据及边界](docs/tuesday-demo/public-immutability-record.md)。
- 所有者、超级用户及有 INSERT 权限的角色仍可绕过或伪造，当前尚无正式迁移/运行角色分离，应用启动也不自动验证触发器；真实授权、审校、旧库升级和正式恢复仍未完成。独立实例已停止，L171 运维手册及活动服务未改。编辑器继续暂缓。

### A2 本人主题修订历史（L184-EA，2026-11-30，部分完成）

- 旧 `post_versions` 没有可信作者归属和外键，不能按当前楼层 ID 将旧私稿开放给当前作者。新旁表在主题首楼退回重投或通过更正时，同事务记录被替换的稿件、主题、楼层和作者；本人按当前可见状态和作者资格读取，按记录分页，撤下及无权状态拒绝。旧数据不自动补全或推断，页面明确说明。详见[规则与记录](docs/tuesday-demo/topic-history-record.md)。
- 历史、主题类型、更正、治理、分类和导出组合回归 **103 passed**；之后分页 SQL 小改、补错误作者/删除级联并将本人新历史加入受限导出，最终历史、导出、更正及分类专项 **48 passed**。Chrome 合成库在桌面和 390px 模拟宽度检查历史、同浏览器跨标签换号隐藏与新账号重新请求拒绝；临时服务已关闭。
- 此功能只涵盖启用后的主题首楼和作者本人视图，未公开旧版本，未涵盖回复及附件历史；活动演示仍是旧冻结代码，旧库归属审计、真实设备、其他浏览器及完整回归仍待验。编辑器开发暂缓。

### A2 研究贡献分类（L184-DZ，2026-11-30，部分完成）

- 新增可选的作者自选分类：子问题、局部结果、反例、文献补充、尝试记录；保留旧 `topicKind`、待审权限与审核流程。新增独立旁表和能力声明，不推断旧帖分类；回执、本人列表、站务队列、公开主题与专题列表可显示。分类不是数学审定结果。[字段约定](docs/research-contributions.md)。
- 五类待审及公开、幂等、无效值、旧库升级、权限等相关回归 **106 passed**；随后新增问题关联与退回重投两项并重跑分类专项 **11 passed**，不能将这些数字相加当成全量结果。Chrome 合成账号在桌面及 390px 窄屏验证分类切换、中文草稿和刷新恢复；临时服务关闭。[验证记录](docs/tuesday-demo/research-contribution-record.md)。
- 小程序现有阅读模型和路径 14 passed；独立对照确认同一合成讨论有无新增分类字段时模型输出相同。旧小程序忽略该字段，未在真机或旧 App 实测。
- 修改个人导出前，全站 **1047 passed / 1 skipped**；随后补本人首楼的分类导出，最终分类、导出及主题类型专项 **39 passed**，全站未在最后补丁后重跑。v53 恢复点独立副本重复升级后 2 个主题、5 个楼层行摘要不变；旧代码公开主题读取在副本增添合成分类前后均为 1，完整性及外键检查通过。此旧库样本很小，不能替代真实历史库和完整旧服务的升级回退。
- 切换分类需要重新加载页面，须先确认浏览器草稿保存或复制正文；未改编辑器脚本。活动演示使用冻结旧代码，尚未包含本分类；手机实体机、旧小程序/App、按分类筛选、证据结构及完整浏览器审核发表仍待验。

### A0/A2 受限本机演示入口（L184-DY，2026-11-30，部分完成）

- 新建只监听 `127.0.0.2:18966` 的 HTTPS 本机服务，从已核验 v53 恢复点复制四库，并将当前 `site_app` 按文件摘要冻结；复制前后及副本摘要一致。副本中重置测试账号密码、角色和旧会话；研究审校者可读候选、普通成员和仅站务不能，三者均可读公开讨论，站务可审核。新测试口令只保存在本机用户目录，不写入仓库。
- 实测浏览器登录、真实证书文件校验、游客及三角色路径和服务停止/重启；旧 `127.0.0.1:18965` 进程未变。使用不同回环地址避免两站同名 cookie 因端口不隔离而互相覆盖；在独立浏览器上下文用合成旧站 cookie 验证新站登录后旧 cookie 保持。新服务关键源码与 L184-DX v15 浏览器流程所用文件散列一致。[入口及账号说明](docs/tuesday-demo/README.md) · [脱敏结果](docs/tuesday-demo/guarded-demo-result.json)。
- 限制：仅本机、自签名证书、合成账号，研究角色保护仍是实验，公开批准快照和普通成员问题页未实现；已有讨论由审校者提供地址。提交按钮点击存在已复现时序问题，真实手机、正式身份和逐对象安全审计未完成；不能对公网或真实校园账号开放。旧 18965 服务仍未加此保护。

### A0/A2 受限研究讨论路径联验（L184-DX，2026-11-30，部分完成）

- 在已校验 v53 四库恢复点的新副本上，启用默认关闭的 `archive_editor` 候选访问实验，使用独立审校、成员、站务会话，在自签名本机 HTTPS 和 Chrome 1100 / 390px 视口分别走通查题、提交来源摘要及稿件修订绑定意见、主题待审及通过、问题页回链、成员关注和收藏、引用待审及通过、原楼、审核通知回本人记录及楼层。普通成员访问候选题及审校页均 404，但可读已公开讨论；新评论隐藏直到站务通过。三账号为三个浏览器上下文，不是同标签退出换号。见[联验回执](docs/tuesday-demo/guarded-journey-v15-record.md)、[结果 JSON](docs/tuesday-demo/guarded-journey-v15-result.json)。
- 两个视口的提交按钮在本次自动点击中均出现按下命中按钮、松开命中草稿区域且未发送 POST；脚本在确认没有 POST 后使用按钮聚焦加 Enter 继续，回复提交也发生过未触发 click。v14 中窄屏两次点击成功，说明存在时序性；尚未验证根因或实体触屏。用户要求编辑器暂缓，未修改相关产品代码。
- 未完成：该保护不能为普通成员提供候选问题页或问题回链，手工发布的讨论文字不会自动识别私有内容；局部结果、反例、文献补充没有独立结构化类型。页面路径不含公式、附件、表情等 W3 验收；真实师生身份、正式授权和公网仍未验。活动演示服务和原四库均未修改。

### A1 独立原型公开快照阅读（L184-DW，2026-11-30，部分完成）

- 在 `ai_math_recommend/apps/web` 增加“已发布”视图，按题号、关键词和领域查找、分页、抽取并查看原文、说明、来源与 MathJax 公式。详情支持可重新请求的 `#public/<题号>`；页面重新聚焦时核对最新公开状态。该视图只调用默认关闭的实验公开 API，失败不回退内部题库；已送达浏览器的数据不能被撤回。
- 新建 PostgreSQL 17.12 回环合成实例 `cluster-v35` 与空库 v3；使用合成账号通过真实审校和管理员发布 API，浏览器在 1100 / 390px 读取合成题。随后修改草稿，验证旧公开投影不变、旧审批重发 409；撤下后详情 404、抽取为空，模拟失焦再聚焦会重新核对并清除旧页面。领域筛选、受控链接和公式源码均已检查。发布写入经 HTTP 测试客户端完成，不是审校人员的浏览器操作；实例与服务已停止。[结果](docs/tuesday-demo/web-publication-result.json) · [桌面](docs/tuesday-demo/web-publication-pg-1100.png) · [窄屏](docs/tuesday-demo/web-publication-pg-390.png)。
- 合成及真实 PostgreSQL 浏览器专项最终 **2 passed**；最终版本标记小改之前，原型全套 **308 passed / 5 skipped**，之后重跑专项；金标准结构 30/30。跳过项含未配置 PostgreSQL 的可选项，不等同全部数据库路径已通过。
- 复测先前数学浏览器用例时，因共享截图环境变量，意外覆盖了 5 张既有 `web-math-*.png`；它们现为本轮同样例与视口的复测截图，原图未保留。已更新验收表，不把它们当作原时点的证据。
- 此页面属于独立原型，不是社区网站；实验仅用于合成数据，默认关闭。真实师生登录、对象授权、真实题卡许可与人工批准、真实 HTTPS、实体手机以及在途请求和缓存撤销仍未验收。

### A0 社区研究角色边界实验（L184-DV，2026-11-30，部分完成）

- 现有 v53 活动服务仍有普通成员读取待审候选的已实测缺口；本轮实验默认关闭，未重启或更新该服务。校园模式显式启用时，服务端按当前 `archive_editor` 角色控制候选、搜索、来源、内部页、关联及本人研究意见导出；普通社区内容保留。实验隐藏所有问题，因为尚无可信的已批准公开快照；这不是对象级授权或正式发布。
- 在错误路径复现并修复：普通成员提交问题事件失败时，旧表单错误页会展示候选标题；只有 `overall_verifier` 而无研究角色的账号亦不得通过该入口操作或探测。新闻投稿与编辑的关联编号、旧分页游标、导出中撤权和讨论链接重核均加入隔离测试。
- Windows 本机合成 SQLite 与真实 Chrome 1100 / 390px 视口检查；桌面及窄屏在撤权后模拟页面失焦/恢复，已打开讨论中的研究关联隐藏，后续 API 不返回关联。浏览器夹具通过 HTTP 回环和测试适配器模拟受信任 HTTPS 来源，不代表真实 TLS 或手机验收。页面隐藏不能收回此前已发送的数据。
- 只读校验 v53 恢复点并复制到 `_scratch/l184-role-v53-v1`，在副本使用合成账号检查一张真实候选及来源：审校可读、普通成员不可读或探测、撤权后新请求不可读、普通讨论仍可用。[脱敏回执](docs/tuesday-demo/research-role-v53.json)。该副本的既有 `archive_active` 非空批次及 `archive_snapshot` 均为 0；即使未来采纳旧批次机制，当前副本也没有可供公开阅读的批次。独立专项及相关回归 **124 passed**；网页全量 **1027 passed / 1 skipped**，1 条 Starlette 弃用提示，耗时 473.96 秒；`node --check` 通过。关键文件含并行车道 `internal_archive.py` 在全量前后所核对的 SHA-256 一致，但工作区非 Git 固定快照。
- 仍需逐对象权限、可信发布快照、真实身份与 HTTPS、在途请求和缓存撤销、全入口审计，以及与研究车道协调后在独立服务集成；合成截图不是最终上线证据。

## 任务状态

| 卡片 | 状态 | 说明 |
| --- | --- | --- |
| W0-01、W0-02、W0-03、W0-04、W0-06 | 已完成 | 基线见下方逐卡回执。 |
| W0-05 | 已完成 | 已续接 L178，核对现有代码、参考源码、测试和浏览器基线。 |
| W1-01 | 已完成 | 新增窗口 API，旧全量 API 保持；回执见下。 |
| W1-02 | 已完成 | 网页分段、跳楼、旧链接和无 JS 检查通过。 |
| W1-03 | 部分完成 | 单楼分享、窗口 API、通知回链和回复发表回跳已验；新闻车道回链待 L182。 |
| W1-04 | 已完成 | 只看楼主、作者追踪和倒序可用；目标冲突回全部。 |
| W1-05 | 部分完成 | 增量列表返回定位、权限重核及楼层复制回退已验；W1-03 新闻回链前置待 L182。 |
| W1-06 | 已完成 | 窗口内的本人赞同、访客提示及撤楼边界已验。 |
| W3-01 | 已完成 | L178 现状与 B07–B13 差距表已建立，原有修改全部保留。 |
| W3-02 | 已完成 | 普通及引用回复、公开回楼和待审回本人记录已验。 |
| W3-03–10 | 部分完成 | 格式、公式、表情、附件、草稿、用户候选、权限矩阵与两种宽度的写作链路见逐卡回执；真实设备、跨端和性能对照等仍待完成。 |
| W2-01 | 已完成 | 导航当前栏目和窄屏键盘菜单已验；关注入口随 W4 接入。 |
| W2-02 | 已完成 | 专题目录搜索、分组和公开主题计数已验。 |
| W2-03 | 已完成 | 专题页置顶、类型筛选和分页已验。 |
| W2-04 | 已完成 | 讨论列表接通排序、专题筛选和原生下一页。 |
| W2-05 | 已完成 | 经典/卡片和公开图片筛选已验。 |
| W2-06 | 已完成 | 专题名称、讨论专题与类型搜索及原生分页已验。 |
| W2-07 | 已完成 | 三处渐进加载、失败恢复及原生分页已验。 |
| W2-08 | 已完成 | 桌面和手机首页至搜索、讨论往返已验。 |
| W4-01 | 已完成 | 关注、收藏增量表及所有权外键验证通过。 |
| W4-02 | 已完成 | 专题及用户关注、取消和隔离验证通过。 |
| W4-03 | 已完成 | 收藏、分组管理及删除/移动并发已验。 |
| W4-04 | 已完成 | 收藏搜索、排序、分页与可见性复核已验。 |
| W4-05 | 已完成 | 三种关注动态及账号、屏蔽和撤回核验通过。 |
| W4-06 | 已完成 | 关注导航、双账号完整路径已验。 |
| W5-01 | 部分完成 | 登录和演示注册已验；真实邮件及非试用/非演示注册仍待核对。 |
| W5-02 | 部分完成 | 本人中心入口、角色条件、访客登录回跳及桌面/390px 已验；BX 补我的发表换号保护和主题修订找回；W5-01 的真实邮件前置尚未验收。 |
| W5-03 | 部分完成 | 公开资料、默认头像、贡献分页及原楼跳转已验；W5-01 邮件和 W1-03 新闻回链前置仍待完成。 |
| W5-04 | 部分完成 | 资料表单会话校验、默认头像及网页 PNG 上传裁剪已验；真实邮件前置、跨端头像与设备仍待验。 |
| W5-05 | 部分完成 | 最近阅读、系统/亮/暗外观和页头隐私显示经双浏览器两宽度检查；BV 改善个人列表对比，BW 补社区帮助；真实设备及全部页面样式仍需验收。 |
| W5-06 | 部分完成 | 公开回复通知去重、待审隐藏、审核通过及旧库兼容已验；退回修改和拒绝未实现。 |
| W5-07、W5-08 | 部分完成 | 通知筛选、未读、跨标签同步及公开提及通知已验；BY/BZ 修复更正通知回跳，CA/CB 补主题及回复审核通知回跳；App、推送及真机仍待完成。 |
| W6-01 | 已完成 | 锁定与解锁、站务私有记录、权限和回复并发已用隔离数据验收。 |
| W6-02 | 已完成 | 专题置顶、禁入热门和操作审计已验；历史重复置顶在展示时去重。 |
| W6-03 | 已完成 | 七日、三十日及北京时间历史日期页面已验。 |
| W6-04 | 已完成 | 公告草稿、预览、发布、撤下和生效时间已验。 |
| W6-05 | 已完成 | 编辑精选、首页推荐切换与讨论页稳定轮换已验。 |
| W6-06 | 已完成 | 公开高赞回复索引、原楼跳转及公开统计口径已验。 |
| W6-07 | 已完成 | 举报、独立复核、锁帖、撤下恢复及四类角色联验通过；保留跨端和附件完整性限制。 |
| W1-07 | 部分完成 | 两种合成长帖、双浏览器和无脚本回链已验；新闻车道回链及真实设备未完成。 |
| W5-09 | 部分完成 | 内容不可用、服务故障、安全重试和异常 URL 已处理；BU 补验关注及收藏翻页焦点；加载、空态、屏幕阅读器及真机仍待全站核验。 |
| W7 | 部分完成 | 隔离升级、回退和权限泄露预研见回执；完整升级与交付验收仍依赖前置任务。 |

### W5-09 列表末页键盘焦点（L184-BD，2026-11-29，部分完成）
- 参考 CC98 `Forum@d25e2e41/Components/Search/Search.tsx` 第 41–91 行的增量、失败重试与末页状态，以及 `CC98-PWA@48a97c01/src/hooks/useInfList.ts` 的加载状态；没有复制上游代码。
- 旧增量列表到达末页时隐藏当前链接，键盘焦点落到页面主体。`site_app/static/list-more.js` 现在仅当焦点仍在该链接时将焦点移到末页状态，再隐藏链接；用户在请求期间自行移动焦点时不抢回。讨论、专题、搜索、关注和收藏模板更新脚本版本，原生 GET 分页不变。
- 自动检查：`node --check site_app/static/list-more.js` 通过；搜索、讨论、专题、关注动态和收藏列表专项 `uv run --locked --no-sync pytest -q tests/test_search_web.py tests/test_discussion_list_web.py tests/test_community_page_web.py tests/test_following_feed.py tests/test_bookmarks_list.py` 为 23 passed、1 条依赖弃用提示。首次专项命令写错测试文件名，没有执行测试，修正后重跑。
- 浏览器：独立 `%TEMP%/community-l184-list-focus-v1.sqlite`（从既有合成夹具复制）、18953；`docs/worklog/l184/list-focus-browser.js` 先在 Chromium 复现末页焦点丢失，修复后 Chromium 158、Firefox 159 各 1100×844 / 390×844 用键盘走搜索、讨论和专题末页；模拟 500 后重试、700ms 慢响应期间移动焦点，以及禁用 JS 后原生搜索翻页。截图 `list-focus-{chromium,firefox}-{1100,390}.png`。测试浏览器与服务已关闭；没有操作真实用户数据库。
- 限制：仅验证页面语义和浏览器焦点，尚未实测屏幕阅读器及真实移动设备；关注与收藏使用同一脚本但本轮未逐入口浏览器复验，W5-09 仍部分完成，未部署。

### W5-02/W6-07 风评页账号切换保护（L184-BE，2026-11-29，部分完成）
- 参考 CC98 `Forum@d25e2e41/Components/UserCenter/Navigation.tsx` 的本人入口及 `Components/NotificationController.tsx` 的跨标签同步；上游未提供本站私人理由的保护规则，本站复用已用于举报和收藏页的账号核对组件，没有复制源码。
- `reputation-session-diagnostic.js` 在独立合成站用两个账号复现：原账号的风评私人理由在另一标签直接换号后仍可见。`templates/reputation.html` 接入既有 `_private_session_head.html`、`_private_session_status.html` 和账号核对脚本，失败时隐藏旧内容并允许重试，身份变化后提供重新打开当前账号页面；原表单、CSRF、服务器权限与接口未改。
- 18954 与全新 `%TEMP%/community-l184-reputation-session-v1.sqlite`，`reputation-session-seed.py` 仅向该独立服务写合成举报与处理决定。`reputation-session-browser.js` 在 Chromium 158、Firefox 159 各 1100×844 / 390×844 验证网络失败、键盘重试、未提交申诉文字保留、直接换号隐藏旧理由及页头、新账号接口不含旧理由、重新打开和离开页面后换号再后退；390px 无 JS 可访问原生申诉表单。截图 `reputation-session-{chromium,firefox}-{1100,390}.png`。首次后退断言只接受换号提示，实际历史回到登录页而超时；修正为同时检查登录页、新账号页面或隐藏的旧页，并另测先离开再换号后退。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_appeal_adjustment.py tests/test_moderation_withdrawal.py tests/test_account_navigation.py tests/test_notification_inbox.py` 为 42 passed、1 条既有依赖弃用提示。测试服务和本卡浏览器已关闭；未部署。
- 限制：账号变化自动隐藏依赖 JavaScript、焦点或跨标签事件；无 JS 需手动刷新，已发送到浏览器的数据不能撤回。换号后的未提交申诉仍在隐藏的旧页面中，重新打开页面会丢失未提交输入；本轮只验证网络故障重试时输入可恢复，未实测屏幕阅读器和真实手机。

### W5-02 屏蔽名单账号切换保护（L184-BF，2026-11-29，部分完成）
- 参考本轮查阅的 CC98 `Forum@d25e2e41/Components/UserCenter/Navigation.tsx` 本人中心入口与 `NotificationController.tsx` 跨标签同步；上游源码未规定本站的私人屏蔽名单换号策略，复用本站现有私人页面核对组件，没有复制源码。
- 合成两个账号下 `blocks-session-diagnostic.js` 先复现换号后旧标签仍可见屏蔽名单。`templates/blocks.html` 对已登录页面接入账号核对、失败重试及重新打开入口；未登录的表单错误页仍直接显示，既有 CSRF、服务端账号隔离和屏蔽 API 未修改。
- 隔离 `%TEMP%/community-l184-blocks-session-v1.sqlite`、18952；`blocks-session-seed.py` 只打开该临时库写一条合成屏蔽。`blocks-session-browser.js` 在 Chromium 158、Firefox 159 各 1100×844 / 390×844 验证核对失败隐藏名单、键盘重试、换号隐藏旧名单及身份、新账号 API 隔离与重新打开；390px 无 JS 可见本人表单，访客非法提交仍收到 401 及登录提示。截图 `blocks-session-{chromium,firefox}-{1100,390}.png`。
- 自动检查：账号、关注及屏蔽专项 26 passed；`tests/test_writing_csrf.py tests/test_html_flow.py` 39 passed，均有 1 条既有依赖弃用提示。服务和本卡浏览器已关闭，未部署。
- 限制：自动隐藏依赖脚本、焦点或跨标签事件；无 JS 需手动刷新，不能撤回已发送到浏览器的数据。屏幕阅读器、真实设备及其他未接入私人页面仍待验。

### W5-02/W6-07 申诉文字换号后找回（L184-BG，2026-11-29，部分完成）
- 参考 `Forum@d25e2e41/Components/UserCenter/Navigation.tsx` 和 `NotificationController.tsx` 的个人入口及跨标签更新；上游未规定本站私有申诉恢复策略，本站自行扩展既有账号核对组件，未复制源码。
- 风评页在检测到账号切换或登录失效且有未提交申诉时，提供“核对原账号并找回申诉”。只在已有账号摘要接口确认当前 handle 与原页一致后，把内存中用户输入的文字放入只读复制区；旧处理理由和原提交表单仍隐藏。最新风评页从新标签打开并取得新会话令牌；没有把文字写入浏览器持久存储或服务端。
- 换号、窗口重新聚焦、页面恢复或迟到请求使找回区重新隐藏并作废旧请求；不匹配、未登录、网络失败及超时不显示文字。`_private_session_status.html` 的找回区仅风评页启用；共享脚本版本更新并保留其他私人页面既有逻辑。
- `appeal-recovery-browser.js` 在 Chromium 158、Firefox 159 各 1100×844/390×844 验证错误账号、登出、网络故障重试、旧成功响应在换号后迟到、原账号找回、键盘全选、再次换号、空表单不出现入口以及新标签新令牌；包含 HTML 脚本字符串的用户输入只以文本显示。`appeal-recovery-private-pages.js` 两浏览器两宽度复验收藏、关注、通知、更正记录及屏蔽管理在换号后隐藏。截图 `appeal-recovery-{chromium,firefox}-{1100,390}.png`。
- 隔离 `%TEMP%/community-l184-appeal-recovery-v1.sqlite` 与本机 18951；专项自动检查 50 passed、1 条既有依赖弃用提示，`node --check` 通过。最终全站 `uv run --locked --no-sync pytest -q` 为 684 passed、1 条既有依赖弃用提示，359.96 秒；其他车道并行，以本次运行工作区为准。未部署。
- 限制：找回依赖原标签页及其内存；刷新、关闭标签或浏览器崩溃后不能恢复。此机制和现有私人页一样依赖 JavaScript 及账号变化/焦点事件，无法从已收到数据的设备撤回内容；未实测真实手机或屏幕阅读器。

### W5-02/W5-05 个人中心换号核对（L184-BH，2026-11-29，部分完成）
- 对照 `Forum@d25e2e41/Components/UserCenter/Navigation.tsx` 的本人中心导航及 `NotificationController.tsx` 的跨标签更新；本站账号隔离按既有私人页面规则实现，未复制上游源码。`account-session-diagnostic.js` 在合成双账号下复现另一标签直接换号后，旧个人中心仍显示原账号昵称和退出入口。
- `account.html` 复用现有核对组件，针对身份区域、本人导航和退出操作单独隐藏；扩展共享脚本以同时切换明确标记的账号相关区域。外观设置与最近阅读保持独立，账号接口失败时仍能调整外观及清空本标签保存的阅读记录；账号被确认已变化时，最近阅读原有服务端核验会清空旧链接并隐藏清除按钮。错误提示明确“账号信息和账号操作已隐藏”。
- 使用 BG 的隔离 18951 与 `%TEMP%/community-l184-appeal-recovery-v1.sqlite`；`account-session-browser.js` 在 Chromium 158、Firefox 159 各 1100×844/390×844 验证模拟账号摘要和最近阅读接口失败、外观选择、离线清除、键盘重试、已有阅读记录时切换账号、旧身份/导航/退出与旧阅读链接隐藏，以及重新打开当前账号；390px 关闭 JS 仍能访问本人导航和退出。截图 `account-session-{chromium,firefox}-{1100,390}.png` 与 `account-session-failure-{chromium,firefox}-{1100,390}.png`；接口错误为模拟，非真实离线或手机。
- 最终专项 `tests/test_account_navigation.py tests/test_recent_reading.py tests/test_appearance_web.py tests/test_w17_account.py tests/test_appeal_adjustment.py tests/test_bookmarks_list.py tests/test_following_feed.py tests/test_notification_inbox.py` 共 41 passed、1 条既有依赖弃用提示；`node --check` 通过。共享脚本修改后申诉找回和收藏、关注、通知、更正及屏蔽页再次通过双浏览器两宽度脚本。此前全站 684 passed 是 BH 修改之前的结果，不作为本卡最终全站结果。
- 限制：自动隐藏依赖 JavaScript 和账号变化/焦点事件，无 JS 须手动刷新；如果账号核对与最近阅读接口均不可用，无法判断是否已换号，离线清除仍作用于当前标签原先保存的账号记录。已收到浏览器的数据不能撤回，真实手机和屏幕阅读器未验；未部署。18951 与本会话浏览器已关闭。

### W7-01/W7-03 合成回退权限边界（L184-BI，2026-11-29，前置未完成）
- 参考 `Forum@d25e2e41/README.md` 确认该仓库是网页前端、`Components/UbbEditor/buttonConfig.json` 确认回复后可见入口；不能由此推断 CC98 服务端或回退方案。本站在已有冻结旧版本与隔离实验基础上自行检查，没有复制上游代码。
- 原 `ops/rollback_rehearsal.py` 只以旧申诉显示和撤下图片两项决定 `rollback_ready`，未检查受限内容，而且仅凭合成样本无法授权实际回退。现加入合成受限楼层、系统引用和关联 PNG，确认 API/HTML 确实包含目标楼层、引用指向目标、作者能读取附件，再分别检查当前版与固定 `f11716c` 旧版的访客正文、网页、引用和附件。结果表明当前版均隐藏，旧版四条路径均暴露；`legacy_sample_checks_passed` 仅反映这些样本，`rollback_ready` 固定为 false。独立单测还验证即使所有样本通过也不能得到回退许可。
- 自动检查：先添加断言，在旧演练因缺少权限结果而失败；最终 `uv run --locked --no-sync pytest -q ops/test_rollback_rehearsal.py ops/test_recovery_rehearsal.py tests/test_reply_visible.py tests/test_inline_quotes.py tests/test_public_attachments.py` 为 53 passed、1 条既有依赖弃用提示。首次扩展时误以为上传前后 PNG 字节不变，实际上传会规范化；改用读取状态和 PNG 签名后复验。CLI 结果保存为 `docs/worklog/l184/rollback-readiness-result.json`，只含合成信息。
- 浏览器：`rollback-isolation-audit.py` 产生全新合成升级库、升级前快照及保全副本；`rollback-readiness-browser-seed.py` 用 SQLite 在线备份产生独立新/旧服务副本，并只读 `git archive` 固定旧版 `7db30a2c` 至临时目录。Chromium 158、Firefox 159 各 1100×844/390×844、无 JS 验证新代码访客看不到受限正文和引用且附件 404，旧代码读取升级后副本时正文及引用可见且附件 200，旧代码读取升级前快照时新楼不存在且附件 404。脚本 `rollback-readiness-browser.js`、截图 `rollback-readiness-{new,old}-{chromium,firefox}-{1100,390}.png`；三个回环服务和本卡浏览器已关闭。
- `ops/recovery.md`、`docs/rollback-boundaries.md` 说明本地演练不能批准真实回退。注意 L171 车道的 `ops/staging/README.md` 仍有先切旧版再核对当前库的旧指引，与本次结果冲突；本卡没有改动该车道文件或运行中的发布，应由该车道同步更正。在完成停写、一致性备份、权限复核和恢复点后写入对账前，不能将旧版接入升级库。演练未接入实际发布流程，也不构成可无损生产回退。

### W5-04 网页头像与裁剪（L184-BJ，2026-11-29，部分完成）
- CC98 参考：`Forum@d25e2e41/Components/UserCenter/ConfigAvatar.tsx` 的本地图像选择、裁剪区、预览、加载和默认头像，以及 `CC98-PWA@48a97c01/src/pages/UserCenter/Edit/EditAvatar.tsx` 的手机入口；本站采用可键盘操作的位置/缩放滑块和站内受控 PNG，没有复制上游代码。既有 Pillow 依赖沿用锁定版本，未新增第三方组件。
- 资料设置进入独立头像页面：单张 PNG 最多 2 MiB、宽高至少 160、边长最多 4096 且总像素不超过 800 万；动画 PNG 不支持。服务端按方向信息摆正、裁剪并输出去元数据的 256×256 PNG，公开主页显示受控头像或昵称首字回退。禁用 JS 时表单仍可提交；启用 JS 时本地预览，处理中禁用按钮。浏览器必须在失败后重新选文件，已解析的有效裁剪参数保留。
- 本人上传须邮箱验证及当前会话 CSRF；解码后在事务内重新核验账号、验证状态、CSRF 和头像版本。移除同样核验 CSRF/版本，并保留递增版本避免旧表单覆盖；上传和移除请求体均有限额。公开图片及 404 均不缓存，注销账号停止公开返回。仅新增 SQLite `user_avatars` 表，碰到同名不兼容表中止，不改变旧 `/api/v1/me` 或 `/api/v1/users/{handle}` 字段；存储、备份与删除限制见 `docs/avatar.md`。
- 自动检查：`tests/test_avatar.py` 21 passed，覆盖访客、未验证账号、跨账号/旧令牌、并发提交、解码时会话撤销、恶意或动画 PNG、过大/截断表单、非法裁剪、版本回退、关闭账号、元数据和方向；`node --check site_app/static/avatar.js` 通过。早期相关专项 67 passed，开始后又增加头像测试及修复，不能代替最终全站结果。一次完整回归因发现移除表单未限额主动中止，随后一轮因发现方向问题主动中止，均不计为通过。
- 浏览器：独立 `%TEMP%/community-l184-avatar-v1.sqlite`、本机 18947，`avatar-browser.js` 在 Chromium 158、Firefox 159 各 1100×844/390×844 验证网页选图、键盘裁剪、模拟 600ms 上传状态、公开访客读取、真实 404 默认头像回退、换号保护、移除、失败后保留裁剪参数并重新选图；390px 关闭 JS 也完成上传与移除。最初 Firefox 对对象资源的模拟拦截未生效，改用真实 404 地址核验；截图 `avatar-{editor,public,fallback}-{chromium,firefox}-{1100,390}.png`。
- 带 EXIF 方向的合成 PNG 最初在两浏览器预览蓝色区域而服务端保存红色；补充失败测试并在服务端按方向摆正后，两浏览器最终实际上传、像素核对和元数据清除通过。独立透明 PNG 检查确认 alpha 保留。`avatar-legacy-upgrade.py` 在固定旧版 `7db30a2c` 合成库副本上并发初始化两次，原 7 用户、26 楼和 2 附件不变、完整性正常；旧代码无法显示新头像但保留头像字节，恢复当前版后仍可读。这不是旧代码可安全回退的证明。
- 最终全站 `uv run --locked --no-sync pytest -q` 为 715 passed、1 条既有测试客户端依赖弃用提示，382.07 秒；工作区其他车道并行，以本次运行时状态为准。
- 限制：W5-01 真实邮件前置、真实手机/屏幕阅读器、旧小程序与 App 对新头像的显示、头像存储配额及物理删除/备份保留仍待验或确定；未部署。18947、18946 和本卡浏览器已关闭。

### W0-01 确定工作车道
- 状态：已完成。
- 工作车道和范围：L184；`SESSION_LANES.md` 已登记讨论阅读代码、测试和本台账。L183 问题正文、L182 新闻及 L178 暂停中的编辑器工作受保护；L169 App 仍暂停。
- 前置任务及其证据：无；已阅读总纲、车道、进度与 `EDITOR_L178.md`。
- CC98 参考：桌面 `d25e2e41bbd7ebe08a2a90160ecc09eb50604d20` 的 `Components/App.tsx`，PWA `48a97c015072d5a257e3f9c2d5dcc7a7e4e31522` 的 `src/router/Router.tsx`；均为公开客户端路由。
- 本站变更：登记 L184，L178 标记暂停并记录未完成的附件修改；未修改其他车道文件。
- 验收数据：临时本机 18984、18985 合成服务；既有 8992、8993、8994、8995、8996、8998、8999、18781 监听进程保留。
- 自动检查：检查监听端口与目录；隔离浏览器/服务关闭方式在本记录末尾更新。
- 实际走查：工作车道本身不涉及页面；讨论页基线见 W0-04。
- 兼容与权限：编辑器现有工作未回退；L178 未完成的多格式上传不可视为可部署版本。
- 遗留与下一卡：L178 等 W3；继续 W0-02。

### W0-02 固定参考版本
- 状态：已完成。
- 工作车道和范围：L184，源码和仓库状态只读。
- 前置任务及其证据：W0-01；`SESSION_LANES.md`。
- CC98 参考：桌面 [App.tsx](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/App.tsx)、[README](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/README.md)，PWA [Router.tsx](https://github.com/ZJU-CC98/CC98-PWA/blob/48a97c015072d5a257e3f9c2d5dcc7a7e4e31522/src/router/Router.tsx) 均能打开。
- 本站变更：无；实际开发目录本身不是 Git 检出。独立快照 `community-local-baseline` 的 HEAD 为 `7db30a2`，另有未跟踪 `community-mobile/PLATFORM_WORKSPACES.md`。对 646 个快照已跟踪的网页/移动文件做 SHA-256 比较，原工作目录 31 个不同、0 个缺失；其中含 L178、L180、L181 和其他会话的工作，不覆盖或推定为本车道改动。该比较不覆盖未跟踪文件。
- 验收数据：仅读取本地工作区；Python 3.12.13、Node 22.23.2、uv 0.10.12、Git 2.45.0。
- 自动检查：`git status --short`、`git log -1`、已跟踪文件散列比较完成。
- 实际走查：无适用页面；上游固定链接可访问。
- 兼容与权限：快照不是当前工作区的完整状态；未提交改动和独立数据均保留。
- 遗留与下一卡：项目仓库/发布权限仍依总纲；继续 W0-03。

### W0-03 建立合成测试数据
- 状态：已完成。
- 工作车道和范围：L184，新增 `docs/worklog/l184/make-long-thread.py`。
- 前置任务及其证据：W0-01；现有 `demo_data.py` 的用户、站务与问题样本。
- CC98 参考：S05 的讨论与楼层结构；本站使用原有 ID、作者和引用语义。
- 本站变更：新增只允许创建不存在的目标路径的夹具脚本；不使用真实数据库。初次运行发现种子本身已有撤回的第 11 楼，修正脚本从第 12 楼开始，首次失败的临时库留存未覆盖。
- 验收数据：`%TEMP%/community-l184-thread-100-v1.sqlite` 和 `community-l184-thread-1000-v2.sqlite`；讨论 102、已验证用户 user-a/user-b、站务 s1/s2、撤回 11/57 楼、待审末楼、受限正文和问题 Q-A。
- 自动检查：运行 `.venv/Scripts/python.exe docs/worklog/l184/make-long-thread.py <新路径> --floors 100` 和默认 1000 楼，均成功；重复已有路径会由独占创建拒绝。
- 实际走查：桌面和 390px 均进入隔离长帖，见 W0-04。
- 兼容与权限：样例沿用现有表与楼层号，不修改生产、研究或既有演示数据。
- 遗留与下一卡：合成数据不是正式论坛数据；继续 W0-04。

### W0-04 记录旧行为
- 状态：已完成（本轮记录的是当前工作区基线，包含尚未交付的 L178 修改）。
- 工作车道和范围：L184，只读当前讨论路由、API 和既有测试。
- 前置任务及其证据：W0-02、W0-03。
- CC98 参考：桌面 `Components/Topic/Topic.tsx` 第 57–101、127–157 行和 `Components/Pager.tsx` 第 38–125 行；上游按页导航、分页和提交后定位。本站基线默认一次输出所有公开楼层。
- 本站变更：新增可重放脚本 `docs/worklog/l184/baseline-browser.js`，未改变旧路由或 API。
- 验收数据：100/1000 楼合成库；访客、撤回 57 楼、待审 1001 楼；Chromium 隔离会话，本机 18985/18984。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_read_path.py tests/test_quote_permissions.py -q`，34 passed；涵盖搜索、问题回链、旧楼层状态和引用版本。
- 实际走查：桌面 1100px 100 楼输出 98 楼、HTML 71,822 B、单次 load 65.7 ms；1000 楼输出 998 楼、708,129 B、单次 load 425.7 ms；390px 同一长帖单次 230.3 ms。均为本机、单次、缓存条件未固定的基线，不是稳定性能结论。旧 `#post-70` 在桌面、390px 和关闭 JS 时定位；截图 `docs/worklog/l184/baseline-1000-{desktop,mobile}.png`。
- 兼容与权限：旧 API `?postNumber=57` 保持 `targetState=withdrawn`，返回 998 个公开楼层，不返回撤回或待审楼；访客正文不含受限内容，问题 Q-A 链接存在。此项未替代真实移动设备验证。
- 遗留与下一卡：需 W1 按窗口重测 100/1000 楼、引用和档案返回；继续 W0-06。

### W0-05 对账 L178 编辑器
- 状态：已完成；2026-11-29 按用户先做其他部分、到 W3 再续接的顺序重新领取。
- 工作车道和范围：L178 编辑器与 L184 台账；先只读核对原有文件、截图、测试和隔离浏览器基线。保护 L182/L183、暂停中的 L169，以及 L184 新增的治理与通知逻辑。
- 前置任务及其证据：W0-01、`EDITOR_L178.md` 与 `SESSION_LANES.md`。只读比较 `community-local-baseline@7db30a2`：编辑器脚本、附件上传、服务端权限及多项测试为新增，正文、回复模板、`db.py`、`writes.py`、`read_api.py`、`main.py`、依赖锁等已修改；其中共享文件也包含 L184 和其他既有工作，不能把所有差异归因于 L178。基线仓库另有未跟踪的 `community-mobile/PLATFORM_WORKSPACES.md`，未改动。
- 参考：核对固定版本 CC98 `UbbEditor/components/emoji.tsx`、`buttons.tsx` 和 `utility.ts`，确认按选区插标签、右侧撤销/重做/整篇预览及表情分组署名；截图 `community-design/research/images/cc98/11.png` 为交互参考。用户说明此前后四张是 AC 娘、雀魂等表情系列参考；这些截图及任务所称两张原创母版目前未在可访问文件中发现，不能把第三方角色素材冒充原创或擅自用于发布。核对 Discourse 核心 Math 的 Markdown 分隔符和渲染器、FoF Upload 的类型白名单及 emoji-mart 数据与面板分离；未直接复制这些源码或素材。现有站点复用 KaTeX 0.19.1（许可证在 `site_app/static/vendor/katex/LICENSE`）及 `markdown-it-py` 4.3.0（MIT，锁定于 `uv.lock`）。
- 当前状态：主题、普通/引用回复共享基础工具栏、公式模板、整篇预览与本机草稿；对齐/字号/颜色、外链媒体、受限内容和 20 MB 多格式上传已有实现但未完成本轮闭环验收。回帖成功回跳、提交回执清理、输入法及跨端仍待核；表情组、编辑时公式结果、可选数学键盘、真实 DOCX/TEX 评估及 CC98 同条件性能记录尚缺。服务端受限内容在正文、引用、附件和搜索等已有测试；不能据此跳过 W3-09 的完整权限矩阵。
- 自动检查：现有编辑器、格式、文件、权限、公式、CSRF 与引用专项 101 passed；此前治理完成后全站 492 passed。实际走查：Chromium 1100px/390px，隔离库 `%TEMP%/community-l184-editor-baseline-v1.sqlite`，中文选区粗体、整篇预览返回及刷新恢复通过；脚本 `docs/worklog/l184/editor-baseline.js`，截图 `editor-baseline-{1100,390}.png`。390px 工具栏占据较高首屏，需 W3 改善；这不是中文输入法组合事件或真实手机验收。
- 兼容与遗留：不部署现有未完成附件改动；小程序/App 新格式与真实设备仍需验收。继续 W3-01 建立逐项差距及依赖记录，然后处理可执行的回复回跳、格式、预览和附件卡。

### W0-06 建立执行台账
- 状态：已完成。
- 工作车道和范围：L184，本文件、`SESSION_LANES.md` 和进度总表。
- 前置任务及其证据：W0-01。
- CC98 参考：S00 和项目书第 8–10 节。
- 本站变更：新增逐卡状态及回执；执行时以该台账记录状态，不擅自修改外部项目书原件。
- 验收数据、自动检查、实际走查：以上各卡列明；台账不是功能验收的替代品。
- 兼容与权限：只记录合成环境与必要路径，不记录凭据或私人正文。
- 遗留与下一卡：上一卡 W0-04，下一张可领取 W1-01。

### W1-01 窗口查询
- 状态：已完成。
- 工作车道和范围：L184，`site_app/discussion_window.py`、`site_app/main.py` 的新增 API 路由、`tests/test_discussion_window.py`。
- 前置任务及其证据：W0-04，100/1000 楼旧行为及 34 项回归见上。
- CC98 参考：桌面固定版本 `Components/Topic/Topic.tsx` 第 57–101、127–157 行以及 `Components/Pager.tsx` 第 38–125 行；上游界面按页获取和导航。本站按稳定楼号窗口读取并保留旧客户端全量接口。
- 本站变更：增加 `GET /api/v1/discussions/{id}/post-window`，默认 20、最大 50，支持目标、前后边界、正逆序和公开作者筛选；目标与筛选冲突时回到全量。查询只取窗口楼层及其附件，并在同一 SQLite 快照判断当前用户与受限内容；原详情接口未改变。
- 验收数据：`%TEMP%/community-l184-thread-100-v1.sqlite`、`community-l184-thread-1000-v2.sqlite`；访客和合成已验证用户，撤回楼 11/57、待审 1001 楼。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_discussion_window.py tests/test_read_path.py tests/test_quote_permissions.py tests/test_reply_visible.py -q`，62 passed；覆盖翻页不重不漏、撤回后重查、目标缺失、换权限、旧接口和引用。随后为 W1-02 新增一项尚待实现的网页测试，不属于上述通过数。
- 实际走查：Chromium 隔离会话在 1100px 和 390px 从真实 API 入口请求第 70 楼，均收到 60–79 共 20 楼、约 8,998 B JSON；`docs/worklog/l184/window-api-browser.js` 和 `window-api-mobile.png`。这是 API 实测；网页交互留给 W1-02。
- 兼容与权限：旧 `GET /api/v1/discussions/102` 仍返回 998 个公开楼，旧 `#post-N` 页面不变；隐藏、撤回和待审正文不返回给访客。作者/站务及附件规则复用现有投影；移动端仍使用旧 API。
- 遗留与下一卡：新接口尚无用户可见分页界面；继续 W1-02。仅比较了不同格式的 HTML 与 JSON 大小，不能把它们当作完整页面的性能对比。

### W1-02 网页分页与跳楼
- 状态：已完成。
- 工作车道和范围：L184，`site_app/main.py` 讨论页分支、`templates/discussion.html`、`templates/_discussion_pager.html`、`static/discussion-window.css` 及 `tests/test_discussion_window.py`。
- 前置任务及其证据：W1-01 窗口 API 和 100/1000 楼基线。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Pager.tsx` 第 38–125 行、`Components/Topic/Topic.tsx` 第 57–101 行；借鉴首尾、前后与跳转，本站按稳定楼号而非每页偏移定位。
- 本站变更：旧讨论页增加“分段阅读长帖”入口；分段页提供首段、上一段、下一段、最新楼和楼号输入，显示楼主及发布时间。明确目标使用窗口；无参数旧链接继续完整输出，使仅含 `#post-N` 的旧链接无需 JS 仍能定位。登录用户的点赞状态按窗口查询。
- 验收数据：18984 隔离站和 1000 楼合成库；撤回 57 楼、目标 70 楼和末楼 1000。
- 自动检查：窗口、网页、楼层更正、撤回和档案链接相关回归 65 passed；随后增加楼主及时间显示后，网页和窗口专项 22 passed。全量回归另行记录。
- 实际走查：隔离 Chromium 1100px、390px；从旧页点击分段入口，首段、前后、最新和输入第 70 楼均通过，390px 关闭 JS；撤回楼提示正确，旧 hash 仍包含并定位第 70 楼。脚本 `docs/worklog/l184/window-page-browser.js`，截图 `window-nav-390.png`、`window-page-{1100,390}.png`。同一服务和夹具下窗口首屏 HTML 20,885 B、旧全量页面 811,020 B，分别输出 20 与 998 个楼层；此为单次本机传输体积，不代表所有性能指标。
- 兼容与权限：旧 API 未改；旧无参数页面、问题链接、引用和撤楼回归通过。样式与账号实际权限沿用现有流程；新 URL 在无 JS 下可用。
- 遗留与下一卡：统一新楼层分享、通知与档案回链属于 W1-03；作者筛选的网页控件属于 W1-04。编辑器依用户要求留到 W3。

### W1-04 作者过滤与倒序
- 状态：已完成。
- 工作车道和范围：L184，`templates/discussion.html`、`static/discussion-window.css`、讨论页作者投影和窗口专项测试；未修改编辑器或问题库文件。
- 前置任务及其证据：W1-02 的窗口网页、无 JS 跳楼与旧链接回执。W1-03 并非本卡依赖，可稍后处理。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Topic/Topic-Trace.tsx` 第 9–24、136–173、226–267 行按作者追踪并分页；PWA `src/pages/Topic/index.tsx` 的阅读选择作为窄屏参考。本站以 GET 参数和服务端公开投影实现。
- 本站变更：窗口页提供全部/只看楼主/当前作者及从早到晚/最新优先；每个可追踪作者的楼层可打开其作者流，翻段保留参数。目标楼与作者筛选不符时回全部并显示提示；已关闭账号不显示无法使用的作者追踪链接。
- 验收数据：18984 隔离站、1000 楼合成主题、user-a 与 user-b，楼 11/57 撤回。
- 自动检查：窗口、旧阅读和引用测试 50 passed；补充关闭账号处理后窗口专项 17 passed。此前全站回归 363 passed，运行于本卡最后一次关闭账号补丁之前。
- 实际走查：Chromium 1100px 和 390px，均关闭 JS；选择只看楼主并倒序，首段 999 起、下一段 959 起且无重复；指定目标 60 与作者不符时显示回全部，随后可只看乔北。脚本 `docs/worklog/l184/window-filter-browser.js`，截图 `window-filter-{1100,390}.png`。
- 兼容与权限：旧 API 全量语义与旧 hash 保持；作者查询只接受现存公开账号，已撤回与待审楼不进入窗口。匿名追踪未实现，符合项目书延期决定。
- 遗留与下一卡：继续 W1-03，按并行车道协调新楼层分享及其他入口；W3 编辑器继续暂停。

### W1-06 楼层反馈状态
- 状态：已完成。
- 工作车道和范围：L184，讨论页访客提示、点赞表单成功回跳、窗口和原有点赞测试；不修改评论编辑器。
- 前置任务及其证据：W1-02 的窗口页面、楼层定位和既有点赞服务。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Topic/Topic-Judge-v3.tsx` 第 47–109 行区分提交中、成功和失败。本站继续采用现有非惩罚性赞同操作，不迁移上游评分或扣分规则。
- 本站变更：访客明确看到需登录后赞同；登录用户区分本人状态和总数。点赞/取消成功后跳到 `?postNumber=N#post-N`，不再为该回跳加载完整长帖。已有旧 hash 仍可读。
- 验收数据：18984 隔离站、1000 楼合成主题第 70 楼；访客、楼层作者 user-b 和另一个用户 user-a，独立浏览器上下文。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_discussion_window.py tests/test_like_visibility.py tests/test_html_flow.py -q`，49 passed。首次回归发现旧测试仍断言仅 hash 的重定向，更新为新位置后重跑通过；授权、换号、撤楼和重复提交的保护仍覆盖。
- 实际走查：Chromium 桌面 1100px 和 390px（关闭 JS）；访客只读、两账号状态互相独立，同账号重复赞同计数仍为 1，第二账号赞同后为 2；刷新可见正确状态，成功回跳只加载 20 楼。脚本 `docs/worklog/l184/window-like-browser.js`，截图 `window-like-390.png`。
- 兼容与权限：公开 API 不包含本人赞同状态；Cookie CSRF 与 Bearer 流程、撤回楼的拒绝及旧 URL 回归通过。移动端实体设备未验。
- 遗留与下一卡：W1-03 统一分享和其余来源链接需避开 L178 编辑器及 L183 问题库并行车道；继续不依赖该卡的 W2-04。

### W2-04 新帖和活动排序
- 状态：已完成。
- 工作车道和范围：L184，`site_app/main.py` 讨论列表路由、`templates/discussions.html`、`static/discussion-list.css`、`read_api.py` 快照签名核对、`tests/test_discussion_list_web.py` 和本卡浏览器脚本。
- 前置任务及其证据：W0-04 的旧列表/API 基线；此卡不依赖编辑器或 W1-03。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Topic/Topic-New.tsx` 第 40–95 行，以固定批量取新主题并提供后续加载；本站沿用现有排序和快照游标，先提供原生 GET 下一页。
- 本站变更：`/discussions` 接收 `sort`、公开专题 `community` 和 `cursor`；排序/筛选保留相应参数并清除旧游标，显示发表或最近活动时间，下一页逐次重新投影公开状态。列表主题进入 `?window=1`；过期快照提供带当前筛选的刷新入口。修复共享快照校验：游标中的签名与数据库快照签名都必须匹配当前查询，不能改写游标签名后跨排序复用旧快照。
- 验收数据：`%TEMP%/community-l184-list-v1.sqlite`，100 楼讨论及 25 个新增合成专题主题；18986 本机隔离服务。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_discussion_list_web.py tests/test_read_path.py tests/test_html_flow.py -q`，47 passed；覆盖同时间稳定尾键、专题及排序、换页后撤回、无效和跨排序伪造游标、既有阅读与网页行为。
- 实际走查：Chromium 1100px 与 390px、关闭 JS；专题筛选，首屏 20 条、第二页 18 条无重复，切换活动排序后旧游标消失，打开主题进入窗口，过期游标回到筛选结果。截图 `docs/worklog/l184/discussion-list-{1100,390}.png`，脚本 `discussion-list-browser.js`。首次脚本使用精确 `getByLabel` 未匹配嵌套 select，改用无障碍角色名称后通过；页面控件本身可通过标签与键盘操作。
- 兼容与权限：原 JSON API 和其默认语义未改；隐藏/撤回主题在翻页时重新过滤。旧讨论链接仍可访问，列表新链接使用可分享的窗口入口。
- 遗留与下一卡：卡片视图、媒体过滤与“加载更多”分别属于 W2-05/W2-07；专题目录和其他入口仍按依赖推进。W3 编辑器保持暂停。

### W2-01 顶栏与面包屑
- 状态：已完成，关注入口待 W4 对应能力上线。
- 工作车道和范围：L184，`templates/base.html`、`static/site-navigation.css`、`static/site-navigation.js`、`tests/test_site_navigation.py`；保留 L178 编辑器相关模板和脚本。
- 前置任务及其证据：W0-04 的首页/专题/讨论导航基线和旧链接回执。
- CC98 参考：桌面 `Forum@d25e2e41` 的 `Components/Header.tsx` 顶栏，PWA `CC98-PWA@48a97c01` 的 `src/modules/TopBar/index.tsx`、`src/modules/DrawerMenu/DrawerContent.tsx` 的窄屏导航入口；本站保留自己的栏目名称与样式。
- 本站变更：公共导航标明当前栏目；桌面显示常规导航，窄屏提供原生可展开栏目菜单。菜单支持键盘操作，JS 可用时 Esc 关闭并恢复焦点；保留原生搜索、跳到内容链接和现有面包屑。
- 验收数据：18986 合成列表站；访客，桌面 1100px 和手机宽度 390px。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_site_navigation.py tests/test_read_path.py tests/test_html_flow.py -q`，48 passed。初次回归发现旧进程兼容测试直接渲染模板时不提供 request，已增加无 request 回退并重测通过。
- 实际走查：隔离 Chromium 桌面与手机宽度；手机菜单键盘 Enter 展开、Esc 关闭后焦点回到菜单，关闭 JS 仍可展开并导航至专题。截图 `docs/worklog/l184/navigation-{1100,390}.png`，脚本 `site-navigation-browser.js`。
- 兼容与权限：保留各栏目 URL、游客和登录态原有入口；旧模板直接渲染无 request 时正常回退。未添加尚不存在的关注页面链接，也未改变编辑器状态。
- 遗留与下一卡：关注入口依 W4；继续 W2-02 专题目录。

### W2-02 专题目录
- 状态：已完成。
- 工作车道和范围：L184，`main.py` 的专题目录路由、`templates/communities.html`、`static/community-directory.css`、`tests/test_community_directory_web.py` 及合成夹具。
- 前置任务及其证据：W2-01 导航与 W0-04 公开专题基线。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Board/BoardList.tsx` 第 64–119、125–139 行，按分区展示并允许展开/收起；本站使用原生 details 和服务器端 GET 搜索。
- 本站变更：目录按名称、别名和说明搜索，保留分组展开/折叠、专题说明与公开主题数量；无匹配和无公开专题分别给出状态。目录搜索限长且按现有规范化规则比较，保留原公开 API。
- 验收数据：`%TEMP%/community-l184-directory-v1.sqlite`，包括空专题、私有站务专题和一条特别长的专题名称；本机 18987。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_community_directory_web.py tests/test_read_path.py tests/test_html_flow.py -q`，46 passed；覆盖公开计数、隐藏专题、无匹配、输入转义和长度限制。
- 实际走查：隔离 Chromium 1100px 和 390px，均关闭 JS；键盘折叠/展开、中文搜索、清除、空结果、空专题和长名称无横向溢出通过。脚本 `docs/worklog/l184/community-directory-browser.js`；截图 `community-directory-{1100,390}.png`。
- 兼容与权限：`/api/v1/communities` 未变；只读取公开专题和公开主题计数，隐藏站务专题不显示。
- 遗留与下一卡：继续 W2-03 专题页置顶、筛选与分页；编辑器仍暂缓。

### W2-03 专题页和置顶
- 状态：已完成。
- 工作车道和范围：L184，`read_api.py:community_detail`、`main.py` 专题网页路由、`templates/community.html`、`tests/test_community_page_web.py`；未修改问题库、新闻或编辑器。
- 前置任务及其证据：W2-02 的专题目录及 W2-04 的游标和公开性处理。
- CC98 参考：`Forum@d25e2e41` 的 `Pages/Board/index.tsx` 第 19–40 行组织版面头和内容，`CC98-PWA@48a97c01` 的 `src/pages/Board/index.tsx` 第 31–63 行分开置顶、标签及普通列表。本站沿用既有专题与 `topic_kind`。
- 本站变更：网页提供全部、普通讨论、证明尝试、新问题和未标注筛选；最新/活动排序、下一页与筛选一起保留。置顶在首屏独立显示并从普通列表排除，续页不重复显示；撤下后重新过滤，失效快照可刷新。专题说明与当前公开总数保留，新增主题入口不变。
- 验收数据：`%TEMP%/community-l184-board-v1.sqlite`，45 条合成主题、两个不同类型置顶；本机隔离服务 18988。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_community_page_web.py tests/test_read_path.py tests/test_html_flow.py -q`，47 passed；覆盖置顶去重、类型筛选、页间撤回、空类型、游标过期及旧 API。
- 实际走查：隔离 Chromium 1100px 和 390px，均关闭 JS；选证明尝试后首屏 1 个置顶与 20 条普通主题、续页 2 条且无重复；切换排序、空类型、过期刷新与打开置顶主题均通过。脚本 `docs/worklog/l184/community-page-browser.js`，截图 `community-page-{1100,390}.png`。
- 兼容与权限：原专题 JSON API 的默认参数、置顶及普通列表语义不变；新筛选仅供网页路由传入，公开状态在每页重查。模板为旧服务缺少新上下文字段提供默认值。
- 遗留与下一卡：公告和专题规则的专门管理属于后续 W6；继续可独立推进的 W2-05 或其他依赖已满足的卡。W3 编辑器继续暂停。

### W2-05 列表视图与媒体过滤
- 状态：已完成。
- 工作车道和范围：L184，`read_api.py` 讨论列表和公开图片投影、`main.py` 讨论列表及缩略图路由、`thumbnail.py`、`templates/discussions.html`、`static/discussion-list.css`、列表专项测试。
- 前置任务及其证据：W2-04 的排序、专题筛选和游标。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Topic/Topic-New.tsx` 第 40–95 行及 `Components/Focus/CardTopicSingle.tsx` 第 68–80 行；本站卡片和经典视图复用同一公开主题结果。
- 本站变更：增加经典/卡片视图和“只看图片”过滤；视图切换保留排序、专题、媒体条件和当前游标。仅公开楼层中的公开站内图片进入列表，含回复可见语法的楼层保守排除；缩略图惰性加载，重新核验附件可见性、限制尺寸并清除图片元数据，失效时显示替代文字。候选主题批量复核，查询数量不随每页主题数线性增加。
- 验收数据：`%TEMP%/community-l184-media-v1.sqlite`，45 个合成主题、公开/受限/撤楼/撤附件图片，本机隔离服务 18989。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_discussion_list_web.py tests/test_community_page_web.py tests/test_read_path.py tests/test_public_attachments.py tests/test_reply_visible.py -q`，55 passed；覆盖视图集合一致、过滤与缩略图授权、公开回复后解锁及撤回重锁、损坏权限、查询数与旧 API。
- 实际走查：隔离 Chromium 1100px 与 390px，均关闭 JS；图片筛选首屏 20、第二页 3 条，视图切换保留当前页且无重复。真实缩略图 240×140，受限或撤回图片 ID 未进入页面。脚本 `docs/worklog/l184/discussion-media-browser.js`，截图 `discussion-media-{1100,390}.png`。
- 兼容与权限：原列表 JSON API 沿用默认字段与语义；缩略图 URL 使用与正文附件相同的服务器端权限规则及 no-store。图片过滤目前仅识别站内附件，外链和视频未计入；缩略图处理或资源失效时回退文本。
- 遗留与下一卡：搜索范围和专题搜索按 W2-06 推进，加载更多按 W2-07；编辑器仍暂停。

### W2-06 搜索范围与专题搜索
- 状态：已完成。
- 工作车道和范围：L184，`read_api.py:search`、`main.py` 的搜索路由、`templates/search.html`、搜索范围菜单、`static/search.css`、`tests/test_search_web.py`。
- 前置任务及其证据：W2-02、W2-04 已验，详见前述回执。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Search/Search.tsx`；核对按版面/关键词搜索、首次空结果、后续空页和失败状态。GitHub CLI 凭据不可用，改读公开源码；未复制代码。
- 本站变更：增加独立专题名称范围；讨论可按公开专题和已有类型过滤，过滤绑定快照签名；搜索页提供原生表单、续页和失效恢复。保留旧 all 集合、精确编号优先及受限正文公开投影。
- 验收数据：隔离 `%TEMP%/community-l184-board-v1.sqlite`，45 个合成讨论，本机 18990；另用 pytest 临时库核验撤回和隐藏专题。
- 自动检查：`.venv/Scripts/python.exe -m pytest tests/test_search_web.py tests/test_read_path.py tests/test_reply_visible.py tests/test_site_navigation.py -q`，44 passed；涵盖中文短词、精确编号、空输入、旧参数、跨条件游标、撤回及回复可见回归。
- 实际走查：隔离 Chromium 1100px、390px 且关闭 JS，搜索结果前两页各 20 条、无重复；进入讨论后返回保留页码，专题名称和 Q-A 精确编号可达，手机无水平溢出。脚本 `docs/worklog/l184/search-browser.js`，截图 `search-{1100,390}.png`。
- 兼容与权限：旧搜索 API 默认字段、默认范围和排序不变；新增过滤仅搜索公开讨论，后续请求重新检查公开状态，受限正文不进入结果。补充修复过期索引中已隐藏主题影响游标的问题，候选阶段也检查公开性。选择专题或类型时范围限定讨论；问题、新闻、专题名称不带这些过滤。
- 遗留与下一卡：W2-07 增强加载更多、失败重试及并发状态；W3 编辑器继续暂停。

### W2-07 续页与加载反馈
- 状态：已完成。
- 工作车道和范围：L184，专题、讨论列表和搜索模板，以及 `static/list-more.js`、搜索边界测试和浏览器脚本。
- 前置任务及其证据：W2-03、W2-04、W2-06 已完成，均有可用的原生 GET 下一页。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Search/Search.tsx` 和 `CC98-PWA@48a97c0` 的 `src/hooks/useInfList.ts`、`src/router/index.tsx`；核对增量、空页及路由状态，不复制代码。
- 本站变更：渐进增强下一页，加载中禁止重复请求；成功追加并公告、末页提示，失败保留原结果与重试，快照过期提供重新查询；筛选变化取消旧请求。原始 GET 链接仍可独立打开。
- 验收数据：隔离 45 个主题和 pytest 临时夹具；浏览器另模拟不可见空页、21 条边界、失败与过期快照。
- 自动检查：相关搜索、讨论列表和专题页回归 15 passed；`node --check site_app/static/list-more.js` 通过。随后 `.venv/Scripts/python.exe -m pytest -q` 全站 388 passed、1 项依赖弃用提示。
- 实际走查：隔离 Chromium 1100px 与 390px，讨论和搜索从 20 追加到 40，专题含 2 置顶从 22 追加到 42；500 后重试、双击仅一个请求、600ms 慢响应中更改查询、空页后追加第 21 条、409 恢复均通过；关闭 JS 的原生搜索分页再次通过。脚本 `docs/worklog/l184/list-more-browser.js`，截图 `list-more-{1100,390}.png`。
- 兼容与权限：每次续页请求现有服务端公开投影，不缓存正文；已有结果保留在页面内，重新加载仍由服务端重新核验。原生分页和原 URL 均可用。
- 遗留与下一卡：按 W2-08 串联首页、专题、列表、搜索与讨论验收；W3 编辑器继续暂停。

### W2-08 导航与搜索验收
- 状态：已完成。
- 工作车道和范围：L184，验收脚本和本回执；此卡不修改业务代码。
- 前置任务及其证据：W2-05、W2-07 回执及浏览器脚本。
- CC98 参考：前述 W2-01、W2-06、W2-07 已核对 `Forum@d25e2e41` 搜索/导航和 `CC98-PWA@48a97c0` 增量及路由，本站按自身路径与视觉适配。
- 本站变更：无；新增可重复的跨页面验收脚本。
- 验收数据：隔离 `%TEMP%/community-l184-board-v1.sqlite` 与本机 18990 服务。
- 自动检查：相关导航、公开搜索和权限变更由 W2-01–07 回归覆盖；全站 388 passed、1 项依赖弃用提示。
- 实际走查：Chromium 1100px 和 390px 从首页进入专题目录、按中文搜索专题、进入专题及窗口讨论，浏览器返回专题；再进入最新讨论、用顶栏搜索进入讨论并返回搜索，验证 URL、当前栏目与结果一致。手机菜单通过键盘 Enter 展开，无水平溢出。脚本 `docs/worklog/l184/navigation-journey.js`，截图 `navigation-journey-{1100,390}.png`。
- 兼容与权限：沿用浏览器原生返回；W2-06、W2-07 的撤回、受限正文、无 JS 及快照过期专项为配套证据。
- 遗留与下一卡：W1-03 楼层分享与跨模块回链尚未完成；W3 编辑器继续暂停。

### W5-01 登录与注册验证
- 状态：部分完成。页面与演示流程已验；真实邮件与非试用/非演示配置的注册验证流程未验，不能据此称生产注册可用。
- 工作车道和范围：L184，登录/注册/验证模板、`static/auth-form.{js,css}`、`writes.py` 内同站返回与表单错误局部、`tests/test_auth_form_web.py`；未修改认证凭据处理或编辑器。
- 前置任务及其证据：W0-04 基线已完成。
- CC98 参考：`Forum@d25e2e41` 的 `Components/LogOn.tsx` 和 `CC98-PWA@48a97c0` 的 `src/pages/LogIn/LogInForm.tsx`，核对字段校验、提交中防重、失败和返回；未复制代码。
- 本站变更：保留表单标签及原生 POST；失败保留邮箱/用户名/昵称，不回填密码或验证码；提交状态与离线提示，浏览器返回时恢复按钮；拒绝外站、反斜杠、控制字符及多重异常编码的返回地址，保留同站查询与锚点。仅在实际启用演示夹具时展示演示密码。非试用且无演示信箱时网页注册提示未开放，阻止跳转至不存在的演示信箱。
- 验收数据：`%TEMP%/community-l184-auth-v1.sqlite` 和 `community-l184-auth-demo-v1.sqlite`，18991/18992 隔离服务；未使用真实邮件账号。
- 自动检查：`pytest tests/test_auth_form_web.py tests/test_w17_account.py tests/test_writing_csrf.py tests/test_html_flow.py -q` 52 passed；后续 `pytest tests/test_auth_form_web.py tests/test_bookmarks_list.py tests/test_discussion_list_web.py tests/test_read_path.py -q` 46 passed；`node --check site_app/static/auth-form.js` 通过。覆盖错误账号、未验证、换号、退出及过期、恶意返回地址、非演示环境禁用网页注册；试用环境以替身 SMTP 验证注册、错误验证码、单次验证码与登录。
- 实际走查：Chromium 1100px/390px、有无 JS 均走通错误密码、回车提交、登录后到 70 楼、换号，以及演示注册→演示信箱验证→登录；JS 另模拟离线与慢提交。脚本 `docs/worklog/l184/auth-browser.js`、`registration-browser.js`；截图 `auth-{1100,390}-{js,nojs}.png` 不含验证码。
- 兼容与权限：沿用现有登录会话及服务端校验，未改认证 API；原生无 JS 仍可操作。提交后突然断网使用浏览器原生错误，超时显示检查状态提示；不保存密码。
- 遗留与下一卡：staging 真实 SMTP 和验证码收发未实测；非 staging 且未启用演示夹具时网页已关闭注册，既有注册 API 仍需产品确定真实邮件及兼容迁移策略。W5-02 依赖此卡，暂不领取。继续 W0-04 后独立的非编辑器卡。

### W4-01 关注与收藏数据迁移
- 状态：已完成；仅为数据基础，不提供尚未实现的关注或收藏按钮。
- 工作车道和范围：L184，新增 `site_app/social_schema.py`，在 `db.py:init_db` 增量加载表，并更新演示数据重置顺序；`tests/test_social_schema.py`。
- 前置任务及其证据：W0-04 数据与读路径基线已验。
- CC98 参考：`Forum@d25e2e41` 的 `Components/UserCenter/MyFavortitesManage.tsx` 与 `MyFavoritesPosts.tsx`，核对默认分组、创建/改名/删除和收藏排序；表结构按项目书第 5.5 节实现，未复制源码。
- 本站变更：新增专题关注、用户关注、收藏组和收藏表，用户与分组采用复合外键，限制自关注、账号内重名及重复收藏；重复初始化不覆盖既有行，演示重置先清理新表以满足外键。
- 验收数据：pytest 新库及只含旧结构的隔离数据库副本；`%TEMP%/community-l184-social-v1.sqlite`，服务 18993；未触及正式库。
- 自动检查：`pytest tests/test_social_schema.py tests/test_read_path.py tests/test_public_attachments.py tests/test_auth_form_web.py -q` 42 passed；覆盖新库、旧库、二次迁移、演示重置、跨账号分组、自关注、外键检查和既有读/附件回归。
- 实际走查：迁移后的隔离网页在 1100px 与 390px、无 JS 打开首页与 70 楼均为 200；脚本 `docs/worklog/l184/social-migration-browser.js`。本卡没有可见的新增交互，入口归 W4-06。
- 兼容与权限：既有公开 API 未改；数据库约束只保证归属，写服务仍须独立检查登录、屏蔽、公开性和 CSRF。所有迁移均在隔离数据库，未部署。
- 遗留与下一卡：W4-02 完成关注写入及服务端权限，W4-03 完成收藏分组写入；编辑器仍暂停。

### W4-02 专题与用户关注写入
- 状态：已完成。
- 工作车道和范围：L184，`site_app/social_follows.py`、`main.py` 路由安装与专题状态、`writes.py` 个人主页状态、`templates/community.html`、`templates/user.html` 及 `tests/test_social_follows.py`。
- 前置任务及其证据：W4-01 新表与复合归属约束验收通过。
- CC98 参考：`CC98-PWA@48a97c0` 的 `src/pages/MyFollow/index.tsx`，核对版面关注、用户关注和收藏分流；本卡先交付写服务及两个实际页面入口，动态流在 W4-05。
- 本站变更：API 提供专题和用户的 PUT/DELETE；网页 POST 使用相同事务服务。重复关注/取消幂等，Cookie 请求及表单需 CSRF，Bearer 沿用现有认证；拒绝自关注、双向屏蔽、关闭用户和未公开专题。目标变为不可见后仍可取消，不暴露其存在状态；用户态页面与回执不缓存。
- 验收数据：pytest 独立库，及 `%TEMP%/community-l184-social-v1.sqlite`、18993 服务，两个演示账号。
- 自动检查：`pytest tests/test_social_follows.py tests/test_social_schema.py tests/test_community_page_web.py tests/test_w17_account.py tests/test_visibility_closure.py tests/test_writing_csrf.py tests/test_auth_form_web.py -q`，53 passed，覆盖访客、账号隔离、幂等、CSRF、Bearer、自关注、屏蔽、关闭、专题隐藏及取消。
- 实际走查：Chromium 1100px/390px、关闭 JS，访客看到登录入口；两个独立账号分别关注专题，一方取消不影响另一方；用户关注/取消及自身主页无自关注入口通过。脚本 `docs/worklog/l184/follows-browser.js`，截图 `follows-{1100,390}.png`。
- 兼容与权限：新增 API，不改旧 feed；关注关系仅本人读取，专题页面 `private, no-store`，用户页面 `no-store`。动态流和收藏分组尚未实现。
- 遗留与下一卡：W4-03 收藏分组写服务；W4-05 接入关注流。编辑器继续暂停。

### W4-03 收藏分组与写入
- 状态：已完成。
- 工作车道和范围：L184，`site_app/bookmarks.py`、`templates/bookmarks.html`、账号和讨论页的收藏入口、路由安装及 `tests/test_bookmarks_write.py`；不修改编辑器。
- 前置任务及其证据：W4-01 增量表、W4-02 登录及 CSRF 写服务模式。
- CC98 参考：`Forum@d25e2e41` 的 `Components/UserCenter/MyFavortitesManage.tsx` 和 `MyFavoritesPosts.tsx`；核对默认组、创建/改名/删除、按分组管理，本站使用原生表单与私有 API。
- 本站变更：默认组按账号惰性创建；组名 Unicode 归一化唯一，限制长度及数量；支持创建、改名、删除、保存、移动、取消。删除分组在同一事务将收藏移回默认组；组已删除或属于其他账号时返回可恢复冲突。不可见讨论不能新收藏但允许本人取消。
- 验收数据：pytest 临时库及 `%TEMP%/community-l184-social-v1.sqlite`、18993 隔离服务，两个演示账号。
- 自动检查：`pytest tests/test_bookmarks_write.py tests/test_social_follows.py tests/test_social_schema.py tests/test_discussion_window.py tests/test_html_flow.py tests/test_visibility_closure.py -q`，66 passed。覆盖组名冲突、上限、默认组保护、跨账号、CSRF、可见性、重复操作、移动与删组并发及讨论回归。
- 实际走查：Chromium 1100px/390px、无 JS，从第 70 楼收藏并保留窗口、创建/改名分组、移动收藏、删除后回默认组、取消收藏；第二个账号看不到分组。脚本 `docs/worklog/l184/bookmarks-browser.js`，截图 `bookmarks-{1100,390}.png`。
- 兼容与权限：新增 API，不改旧 API；所有分组和收藏均按当前账号、服务端公开状态和 Cookie CSRF/Bearer 校验，个人页 `private, no-store`。当前管理页的公开收藏列表尚无分页，W4-04 完善。
- 遗留与下一卡：W4-04 收藏列表、筛选及分页；W4-05 关注流；编辑器继续暂停。

### W4-04 收藏列表与查询
- 状态：已完成。
- 工作车道和范围：L184，`site_app/bookmarks.py:list_saved` 和收藏页面、共享 `list-more.js` 空段反馈、`tests/test_bookmarks_list.py` 及浏览器脚本。
- 前置任务及其证据：W4-03 收藏分组与 W2-07 原生及增强续页均已验。
- CC98 参考：`Forum@d25e2e41` 的 `Components/UserCenter/MyFavoritesPosts.tsx`，核对关键词、分组、发表/回复/收藏时间排序与分页；本站以当前公开数据为准。
- 本站变更：新增 `GET /api/v1/me/bookmarks` 和网页分组、中文关键词、收藏/发表/最近活动排序及原生/增强分页。快照签名绑定账号及所有查询条件；每页重查本人收藏和当前公开主题，不返回隐藏题目、链接或总数。
- 验收数据：pytest 临时库，以及 `%TEMP%/community-l184-bookmark-list-v1.sqlite`、18994 服务、25 个合成收藏。
- 自动检查：`pytest tests/test_bookmarks_list.py tests/test_bookmarks_write.py tests/test_social_follows.py tests/test_social_schema.py tests/test_discussion_list_web.py tests/test_community_page_web.py tests/test_search_web.py -q`，27 passed；覆盖同时间稳定排序、过滤、撤回、跨账号/跨排序游标、过期恢复和旧列表回归。共享续页浏览器脚本重跑通过，包含空结果容器但仍有下一页。
- 实际走查：Chromium 1100px/390px，有无 JS；分组、关键词、排序后首屏 20 条、后续 5 条，无 JS 走原生 GET，JS 追加至 25 条。脚本 `docs/worklog/l184/bookmark-list-browser.js`，截图 `bookmark-list-{1100,390}-{js,nojs}.png`。
- 兼容与权限：个人列表及 API `private, no-store`；旧 API 未改。筛选或权限改变会重新投影，过期快照给出重新查询；分页时分组被删除可恢复到全部分组。共享游标拒绝超过 4096 字符的输入。
- 遗留与下一卡：W4-05 按关注专题、作者和收藏生成动态；编辑器继续暂停。

### W4-05 关注动态
- 状态：已完成。
- 工作车道和范围：L184，新增 `site_app/following.py`、`templates/following.html`、路由安装、账号入口及 `tests/test_following_feed.py`。
- 前置任务及其证据：W4-02 专题/用户关注、W4-04 收藏及分页完成。
- CC98 参考：`CC98-PWA@48a97c0` 的 `src/pages/MyFollow/index.tsx`，核对关注版面、用户和收藏三个范围；本站接入现有公开投影、原生分页和独立账号约束。
- 本站变更：新增 `GET /api/v1/me/following-feed` 及 `/account/following`，按专题、用户或收藏筛选，支持专题条件、最近活动及收藏时间排序。动态使用当前关注关系、本人屏蔽和公开性重新查询；用户关闭后不再出现在作者关注范围，签名绑定账号与全部筛选。
- 验收数据：pytest 临时库，以及 `%TEMP%/community-l184-bookmark-list-v1.sqlite` 的独立账号和合成收藏，服务 18995。
- 自动检查：`pytest tests/test_following_feed.py tests/test_bookmarks_list.py tests/test_bookmarks_write.py tests/test_social_follows.py tests/test_w17_account.py tests/test_visibility_closure.py tests/test_read_path.py -q`，53 passed；覆盖未登录、两账号、取消关注、屏蔽、撤回、关闭用户、排序、游标重放及旧 feed 兼容。
- 实际走查：Chromium 1100px/390px，有无 JS；游客跳转登录并返回，账号 A 的用户范围为空、收藏首屏 20/后续 5 条；账号 B 的作者动态可用但看不到 A 的收藏。脚本 `docs/worklog/l184/following-browser.js`，截图 `following-{1100,390}-{js,nojs}.png`。
- 兼容与权限：原 `/api/v1/me/feed` 不改；新页面/API `private, no-store`。收藏组名仅本人可见，翻页对当前关系、屏蔽和可见性重新投影。
- 遗留与下一卡：W4-06 连接导航并完成整套关注/收藏路径验收；编辑器继续暂停。

### W4-06 网页入口与关注收藏验收
- 状态：已完成。
- 工作车道和范围：L184，`templates/base.html` 关注导航、应用支持标记和导航测试；其他页面入口由 W4-02 至 W4-05 交付。
- 前置任务及其证据：W4-02 至 W4-05 的服务端权限、收藏分组和动态流回执。
- CC98 参考：`CC98-PWA@48a97c0` 的 `src/pages/MyFollow/index.tsx` 三个范围，以及 `Forum@d25e2e41` 的收藏分组管理；沿用本站导航和原生表单。
- 本站变更：顶栏增加关注入口和当前页状态；未安装新路由的旧进程不会出现不可用入口。账号页、专题、用户主页和讨论页串联已交付的关注/收藏功能。
- 验收数据：`%TEMP%/community-l184-social-v1.sqlite`，在既有隔离库新增合成主题 800；两个演示账号，服务 18993。
- 自动检查：`pytest tests/test_social_follows.py tests/test_social_schema.py tests/test_bookmarks_write.py tests/test_bookmarks_list.py tests/test_following_feed.py tests/test_site_navigation.py -q`，20 passed；W4-03 已验证移动/删组并发、W4-05 已验证撤回和屏蔽。随后全站 `pytest -q` 414 passed、1 项依赖弃用提示。
- 实际走查：Chromium 1100px/390px，从顶栏关注入口以访客登录并返回，依次关注专题、关注作者、收藏讨论、查看三类动态、换第二账号验证隔离，再取消所有操作；手机菜单键盘 Enter 可达。脚本 `docs/worklog/l184/social-journey.js`，截图 `social-journey-{1100,390}.png`；有无 JS 的独立表单/列表走查见 W4-02 至 W4-05。
- 兼容与权限：导航对游客进入登录；所有私有读取与写入按服务端会话、可见性及 CSRF 校验，旧 feed 保持不变。未部署。
- 遗留与下一卡：W1-03 跨车道回链及 W5-01 真实邮件仍待处理；W3 编辑器继续按用户要求暂停。

### W1-03 旧链接与分享（非编辑器部分）
- 状态：部分完成。单楼分享、窗口 API 和通知回链已验；发表回复回跳、新闻详情和所有跨车道引用尚未全部迁移。
- 工作车道和范围：L184，新增 `site_app/floor_links.py`、讨论窗口与网页单楼链接、通知页及已读回跳、`tests/test_discussion_window.py`；未改编辑器提交或新闻/问题库模板。
- 前置任务及其证据：W1-02 的窗口、跳楼和旧 hash 入口已验。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Topic/Topic-Reply.tsx` 楼层与引用操作；本站统一生成带目标楼号的网页地址，未复制代码。
- 本站变更：网页单楼分享、可见引用和通知生成 `/discussions/{id}?postNumber={n}#post-{n}`；新窗口 API 的楼层 URL 使用同一规则，原讨论详情 API 的 URL 保持旧值。通知已读后的 303 也定位窗口。
- 验收数据：`%TEMP%/community-l184-floor-links-v1.sqlite`，合成 1,000 楼、撤回/待审楼及本地通知，服务 18996。
- 自动检查：`pytest tests/test_discussion_window.py tests/test_w17_account.py tests/test_html_flow.py tests/test_quote_permissions.py -q`，53 passed；覆盖旧 API、新窗口链接、通知回跳、撤楼及引用权限。
- 实际走查：Chromium 1100px/390px、无 JS，旧 `#post-700` 在 998 个公开楼中定位；点击新楼层链接和通知均定位 20 楼窗口，目标可见。脚本 `docs/worklog/l184/floor-links-browser.js`，截图 `floor-links-{1100,390}.png`。
- 兼容与权限：不改变无参数旧全量页或旧 API 的 `publicUrl`；撤回楼只显示不可用状态，不输出正文。新接口链接属于本阶段新增的窗口 API。
- 遗留与下一卡：回复提交后的 303 在暂停中的 L178 写作流程，新闻页面归 L182；两者未动，W1-03 不标为完成，W1-05/07 暂不越过依赖。2026-11-28 隔离夹具曾复现待审引用提前通知；2026-11-29 W5-06 已修复新写入及历史通知读取，普通待审回复审核发布入口仍待后续实现。

### W5-06 通知模型与公开事件去重（部分完成，2026-11-29）
- 状态：部分完成。直接公开回复、历史通知过滤和重放去重已验；现有代码没有普通待审回复的完整审核发布入口，无法验收真实审核后发布闭环。
- 工作车道和范围：L184；`site_app/db.py` 的通知增量字段/索引、`site_app/publication_notifications.py`、`writes.py` 的通知读取和 `_reply` 通知触发段、`templates/notifications.html`、`tests/test_publication_notifications.py` 和本卡工作记录。未修改 L178 编辑器界面、草稿或附件逻辑。
- 前置任务及其证据：W0-04 基线；上一轮 `diagnose-pending-notice.py` 在独立库复现 `reply_state=pending, new_recipient_notifications=1`。
- CC98 参考：`Forum@d25e2e41` 的 `Components/NotificationController.tsx`，核对登录、未读刷新及消息接收入口；本站不复制源码，服务端权限与 SQLite 事务按项目书实现。
- 本站变更：增量加入 `kind`、`event_key` 及唯一/未读索引；已公开回复只向主题作者和可见引用原楼作者发送通用通知，排除本人、关闭账号及双向屏蔽，按收件人和发布事件去重。待审不发送；已存在的历史待审引用通知保留在库中但从 API、网页、未读计数和已读操作隐藏，公开后可复用原记录及已读状态。撤回或屏蔽后重新过滤。事件字段或去重索引与旧库自定义结构冲突时回滚并停止迁移。
- 验收数据：pytest 临时库；`%TEMP%/community-l184-notifications-v2.sqlite` 合成公开/待审主题和历史通知，18997 隔离服务；旧版读取使用 SQLite 备份 `%TEMP%/community-l184-notifications-rollback-v1.sqlite`。
- 自动检查：通知、旧账号、引用、回复可见、关闭账号、窗口及网页路径专项 97 passed；最终通知/旧库/附件迁移专项 36 passed，涵盖并发重放、并发升级、历史记录复用、跨账号、屏蔽、撤回、不兼容字段/索引回滚和已读幂等。最终 `uv run --locked --no-sync pytest -q` 为 438 passed、1 项 FastAPI 测试客户端依赖弃用提示；`--no-sync` 避免更动并行车道共用的虚拟环境。
- 实际走查：Chromium 与 Firefox，1100px/390px、无 JS；收件人页面先不显示历史待审通知，新的待审引用不增加通知，公开引用增加一条并可打开原楼。脚本 `docs/worklog/l184/publication-notifications-browser.js`，截图 `publication-notifications-{chromium,firefox}-{1100,390}.png`；Chromium 首次打开记录了既有 `/favicon.ico` 404。另外用 `simulate-notification-publication.py` 在隔离库模拟状态转换：原历史通知 ID 保留，重放不重复；`legacy-notice-{before,after}.js` 验证网页，不能替代真实审核入口验收。
- 兼容与权限：旧通知 API 返回字段不变；旧版应用可读写升级后的隔离库，但回退旧代码会重新暴露历史待审通知，不能据数据库结构兼容推断权限修复可安全回退。证据 `docs/worklog/l184/check-notification-rollback.py`。未部署。
- 遗留与下一卡：在普通待审回复审核发布入口实现时，同一事务调用 `emit_reply_notifications` 并验证审核权限、版本及意图重放；W5-07 分类/未读和 W5-08 提及解析仍未完成。真实 SMTP、编辑器和附件交接限制不变。
- 清理：本卡启动的 18997 隔离服务及 `l184notify`、`l184notifyfirefox` 会话已关闭；测试数据库和截图保留，未触碰其他车道进程。

### W6-01 锁帖与站务记录（2026-11-29）
- 状态：完成本卡；L184 在暂停的 L178 写入路径内仅新增事务内锁定检查，不修改编辑器、草稿及附件逻辑。仍不得部署未完成验收的编辑器和附件功能。
- CC98 参考：`Forum@d25e2e41` 的 `Components/Topic/Topic-TopicManagement-v2.tsx`、`Topic-PostManagement-v2.tsx`、`Topic-ManageHistory.tsx`。上游前端依据当前状态切换锁定/解锁，传入理由，成功后更新页面并关闭管理界面，失败提示；上游支持设置锁定天数，本卡按项目书实现手动锁定/解锁，定时解锁尚未实现。未复制第三方源码。
- 实现：旧库增量添加主题锁定字段及主题操作记录；不兼容的同名字段或表使迁移中止、保留数据。站务在同一写事务重新核验角色、公开状态和版本，记录理由和版本变化；同一请求重试返回原回执，正文或目标变化则冲突。公开页面只显示锁定状态，理由及操作记录仅站务可见。回复事务在写入前判断锁定，已成功回复的重试仍返回原回执。
- 测试：锁帖/通知/附件及旧库迁移专项 43 passed；包括游客、普通用户、撤销站务角色、CSRF、重复意图、版本冲突、真实 SQLite 并发锁帖与回复、旧库重复升级及结构冲突回滚。最终代码 `uv run --locked --no-sync pytest -q` 全站 447 passed、1 项测试客户端依赖弃用提示；后续 W6-02 测试已创建但不在此轮收集内。
- 浏览器：Chromium 桌面 1100px 和手机宽 390px、关闭 JS，使用 `%TEMP%/community-l184-topic-lock-v1.sqlite` 合成数据和独立服务 18996，站务执行锁定、查看记录、解锁；访客只见锁定状态且无法读取理由。无横向溢出，截图 `docs/worklog/l184/topic-lock-{1100,390}.png`，脚本 `topic-lock-browser.js`。浏览器控制台首次加载现有 favicon 404；非手机真机。
- 兼容及后续：旧公开 API 字段不变，旧客户端发回复时由服务端拒绝；回退到不含锁帖校验的旧服务会绕过新状态，不能把结构兼容当作安全回退。未实现 CC98 定时锁定；后续 W6-02 复用操作记录并核验置顶、榜单与撤下。独立浏览器和 18996 服务已关闭，合成库保留，未部署。

### W6-02 专题置顶与禁入热门（2026-11-29）
- 状态：完成本卡；沿用 L184 站务管理及公开专题/热门读模型，不修改 L178 编辑器和附件逻辑。
- CC98 参考：`Forum@d25e2e41` 的 `Topic-TopicManagement-v2.tsx` 中状态驱动的专题固顶/取消、禁止/允许热门及理由提交；专题置顶在本站继续使用 `communities.pinned_topic_ids` 的原有顺序，未复制源码。
- 实现：在同一写事务验证站务、目标当前公开、主题版本及请求意图，增删专题置顶 ID 或修改热门资格，并写入原主题操作记录。不同主题并发置顶不覆盖彼此，重复意图不重复写入；异常的原有置顶 JSON 或不兼容字段中止操作，保留原数据。专题显示时对历史重复 ID 去重，置顶与普通列表不重复；热门过滤不影响讨论正文和公开读取。
- 自动检查：锁帖、通知、附件、旧库、专题与热门专项 77 passed；补充旧数据重复置顶后，置顶和专题专项 12 passed。全站检查在补充历史去重之前启动，455 passed、1 项测试客户端依赖弃用提示；新去重代码由补充专项覆盖。W6-03 测试在全站收集之后新建，未计入此结果。
- 浏览器：Chromium 1100px/390px、无 JS，独立 `%TEMP%/community-l184-topic-placement-v1.sqlite` 和 18996 服务。实际网页完成站务置顶、禁止热门、访客专题和首页检查、重新允许热门及取消置顶；管理理由对访客不可见，页面无水平溢出。脚本 `docs/worklog/l184/topic-placement-browser.js`，截图 `topic-placement-{1100,390}.png`；首次打开现有 favicon 404。不是手机真机。
- 兼容：旧专题 API 字段与排序规则不变；旧版服务忽略新热门资格，回退不能保留禁入热门的效果。撤下的置顶主题即时从公开读模型过滤，但旧置顶 ID 为兼容保留；全站公告和精选分别在后续卡。服务与独立浏览器已关闭，合成库保留；未部署。

### W6-03 热榜时间范围（2026-11-29）
- 状态：完成本卡。沿用原七天得分、计数校验与稳定尾键，新增滚动 30 天榜单和北京时间往年同月同日的历史讨论；历史列表按实际发表时间倒序及 ID 排序，最多 20 条，不推断上游未公开的评分算法。
- CC98 参考：`Forum@d25e2e41` 的 `Topic-Hot-Weekly.tsx`、`Topic-Hot-Monthly.tsx`、`Topic-Hot-History.tsx`，分别请求上游 weekly、monthly、history 并展示主题卡。本站继续使用自有榜单权重和网页样式，未复制源码。
- 实现：`GET /discussions/hot?period=week|month|history` 注册在动态讨论路由前，首页提供入口。服务不可用和空结果提供明确提示；当前公开状态及禁止热门资格在同一读取快照过滤，历史日期与显示时间均按北京时间计算。旧首页 `top_ten` 和原公开 API 保留。
- 自动检查：`tests/test_hot_periods.py`、置顶、锁帖、阅读 API 和网页流程共 66 passed；覆盖 30 天边界、未知统计、同分尾键、北京时间跨日、今年排除、不可见和禁入热门、空榜、上游不可用及旧讨论路由。最终代码全站 460 passed、1 项测试客户端依赖弃用提示；W6-04 新建测试未计入本次收集。
- 浏览器：Chromium 1100px/390px、无 JS，首页依次进入七日、三十日和历史页面，验证两个跨 UTC 日的合成样例及无水平溢出。数据库 `%TEMP%/community-l184-hot-periods-v1.sqlite`，独立 18996；脚本 `docs/worklog/l184/hot-periods-browser.js`，夹具 `seed-hot-periods.py`，截图 `hot-periods-{1100,390}.png`。首次打开存在既有 favicon 404，非手机真机。
- 边界：历史页按项目书要求使用本站当前公开内容和发表时间，并非声称复现 CC98 服务端历史热度排序；不能替代 W6-07 全角色治理验收。独立服务及浏览器已关闭，合成库保留，未部署。

### W6-04 全站公告（2026-11-29）
- 状态：完成本卡。新增公告草稿、已保存内容预览、编辑、发布、撤下和重新发布；空首页无公告模块。详情及 API 契约见 `docs/site-notices.md`。
- CC98 参考：`Forum@d25e2e41` 的 `Components/MainPage.tsx` 与 `Components/SiteManage/Announcement.tsx`：有公告时首页展示，站务可编辑、预览和提交。本站增加项目书要求的版本、状态、时间窗和事务权限；未复制源码。
- 实现：增量建立 `site_notices`，同名不兼容表中止迁移；开始时间包含、结束时间不包含，含时区的输入统一保存为 UTC。首页只读取已发布且当前生效公告，标题和正文按纯文本转义；主题首页 API 原结构不变。站务操作在同一事务复核角色、版本和请求标识；冲突页面保留未保存输入供复制，输入错误可改后重试。
- 自动检查：公告、锁帖、置顶与榜单专项最终 29 passed；包含游客/普通用户/站务、CSRF、两名站务并发、开始/结束边界、时区、重复意图、冲突保留、纯文本转义和不兼容旧表。全站 467 passed、1 项测试客户端依赖弃用提示；全站启动后又补了公告预览、严格参数验证和历史未知回复数展示，上述最终专项覆盖这些变更。
- 浏览器：Chromium 1100px/390px、无 JS，从站务审核入口新建、预览、发布及撤下；游客只看到已发布内容且撤下后立即消失。隔离库 `%TEMP%/community-l184-site-notices-v1.sqlite`、独立 18996；脚本 `docs/worklog/l184/site-notices-browser.js`，截图 `site-notices-{1100,390}.png`。首次打开既有 favicon 404；非手机真机。复验首次脚本选择器因同时匹配正文和输入框失败，收紧为预览区域后两种宽度均通过；失败产生的草稿仅留在合成库。
- 兼容：旧版服务不读取公告表，回退后首页不会显示新公告；未在真实站点或 SMTP 部署。测试服务与浏览器已关闭，合成库保留。继续 W6-05 精选与推荐。

### W6-05 精选与推荐（2026-11-29）
- 状态：完成本卡。站务在公开讨论管理页维护理由、来源、顺序及可选有效期，可启用或撤下；首页键盘切换推荐阅读，讨论页“可能错过”支持稳定轮换。契约和候选规则见 `docs/featured-topics.md`。
- CC98 参考：`Forum@d25e2e41` 的 `MainPage.tsx` 推荐阅读组件与 `Components/Topic/Topic-Recommended.tsx` 随机精选及换一换。本站用 URL 保存选择和轮换位置，以原生链接支持无 JS 与返回恢复；未复制代码。
- 实现：新增 `topic_features`，同名不兼容旧表中止迁移。站务变更在同一写事务校验角色、主题与精选版本、公开性和意图，写入既有操作记录；首页按顺序显示当前有效精选。讨论页合并有效精选和本专题公开讨论，去重并排除当前主题，稳定轮换最多三条；每次读重新过滤主题/专题公开状态与精选有效期，保留既有楼层、顺序和作者参数。
- 自动检查：精选、锁帖、置顶、公告、热榜、长帖和阅读流程专项 98 passed；最后复用站务角色校验与严格整数解析后，精选及治理专项 30 passed。全站 472 passed、1 项测试客户端依赖弃用提示，该全站启动后做的上述局部整理由最终专项覆盖；W6-06 新测试未计入该次收集。
- 浏览器：Chromium 1100px/390px、无 JS，站务编辑两条精选；访客在首页使用键盘 Enter 切换，讨论页检查三条不重复及换一换。独立库 `%TEMP%/community-l184-featured-v1.sqlite`、服务 18996，脚本 `docs/worklog/l184/featured-topics-browser.js`、截图 `featured-topics-{1100,390}.png`。首次脚本在按键后过早读取导致误报，确认页面实际已切换后增加导航等待，两种宽度复验通过；既有 favicon 404，非手机真机。
- 边界：来源为站务填写的纯文本，系统不自动核验；已过期精选如果仍是公开的同专题讨论，可作为普通候选，但不显示过期精选理由和来源。旧服务不读取新精选表，回退会丢失展示。未部署；本卡服务和浏览器已关闭，合成库保留。继续 W6-06。

### W6-06 热门回复与可信统计（2026-11-29）
- 状态：完成本卡。讨论页增加最多五条高赞公开回复索引，链接到原楼；首页显示公开专题与公开问题列表项目数。口径和限制见 `docs/public-statistics.md`。
- CC98 参考：桌面 `Forum@d25e2e41/Components/Topic/Topic-Reply.tsx` 中的热门回复分支、PWA `CC98-PWA@48a97c01/src/pages/Topic/PostListHot.tsx`；上游具体排序和可信性规则未公开。本站按现有公开楼层赞同数排序，不复制代码，也不把赞同数解释为可信度。
- 实现：仅聚合当前公开主题、专题和回复的赞同，跳过首楼、待审、撤下和无法按现有楼层读模型读取作者的楼；同分按楼号、最多五条，正文时间顺序不变。只展示楼号和数量，不输出正文、引用或附件；下一次读取重新判断当前可见性。公开专题数与专题目录一致，问题数与现有 `problems` 列表一致，论坛不可核对时不伪造专题数。新增 `likes_topic_post` 索引，同名结构冲突中止迁移。
- 自动检查：楼层、窗口、读取和网页专项 66 passed；索引冲突、锁帖、精选和附件专项 33 passed；后补同分和受限正文测试后，最终 `uv run --locked --no-sync pytest -q` 全站 476 passed、1 项测试客户端依赖弃用提示。SQLite 合成夹具查询计划使用 `likes_topic_post`，记录 `docs/worklog/l184/hot-replies-query-plan.txt`，不是性能基准。
- 浏览器：Chromium 1100px/390px、无 JS，首页统计可见；热门索引只出现公开楼 100、101，不出现待审 102 或撤下 103；点击第 100 楼定位原楼。脚本 `docs/worklog/l184/hot-replies-stats-browser.js`、夹具 `seed-hot-replies.py`、截图 `hot-replies-{1100,390}.png`；独立数据库 `%TEMP%/community-l184-hot-replies-v1.sqlite` 和服务 18996，既有 favicon 404，非手机真机。
- 遗留：预查发现现有代码能过滤数据库中已撤下的主题和楼层，但未找到站务直接撤下它们的完整入口；W6-07 须补齐或明确未完成，不能以模拟数据库状态代替实际操作。服务及浏览器已关闭、合成库保留，未部署。

### W6-07 治理与站务验收（2026-11-29）
- 状态：完成本卡。补齐预查发现缺失的单主题、单回复站务撤下及恢复；保留正文、附件、操作记录和原版本。接口、私有理由、恢复检查及限制见 `docs/content-moderation.md`。
- CC98 参考：`Forum@d25e2e41/Components/Topic/Topic-TopicManagement-v2.tsx`、`Topic-PostManagement-v2.tsx`、`Topic-ManageHistory.tsx`；本站遵循既有举报、独立申诉与版本流程，自行实现可恢复治理，未复制上游代码。
- 实现：站务在写事务重验权限、意图、主题/楼层版本及理由，撤下/恢复与审计、作者通用通知、受影响档案状态通知及主题搜索同步原子提交。受影响作者按操作时身份快照读取本人私有理由；其他用户不可读取。恢复须核对撤下记录、作者、版本及源码/引用/附件元数据快照，状态不明或变化拒绝自动恢复；站务可按楼号预览保留源码与附件。首楼只能随主题处理。楼层状态变化保存旧源码版本；汇总计数与实际不一致时标记未知，不编造热度。
- 自动检查：最终 `uv run --locked --no-sync pytest -q` 全站 492 passed、1 项测试客户端依赖弃用提示；治理、附件、引用、回复后可见、档案证据、通知及权限专项 178 passed。微信小程序读取、附件、点赞与通知现有模拟测试 70 passed；不等于真机或与新接口的端到端联验，App 未实测。
- 浏览器：Chromium 1100px/390px、无 JS；访客、主题/楼层作者、被举报者及两位站务真实网页闭环：举报、原处理人不能复核、另一站务撤销决定；锁帖/解锁；单楼撤下、附件私有预览、作者查看私有理由与恢复；精选主题撤下后从首页和热榜消失、第二站务恢复后再出现。脚本 `docs/worklog/l184/governance-acceptance.js`，截图 `governance-withdrawn-{1100,390}.png`；独立库 `%TEMP%/community-l184-governance-v1.sqlite`，服务 18996。浏览器首次加载有既有 favicon 404；宽度模拟非手机真机。
- 性能与回退边界：`withdrawal-benchmark.py` 将已有 1,001 楼合成库备份到 `%TEMP%/community-l184-withdraw-bench-v1.sqlite`，本机 TestClient 三次撤下 13.76–15.14 ms、三次恢复 14.13–15.41 ms；无线上或 CC98 同条件对照，不代表编辑器性能。附件快照核对元数据与大小，不是文件字节独立签名；旧客户端缺少本人处理记录入口，老版服务回退及真机仍需 W7 验收。历史撤下记录缺少可核对快照时不自动恢复。未部署，独立服务与浏览器已关闭，合成库保留。

### W3-01 编辑器接手与差距表（2026-11-29）
- 状态：已完成接手与差距核对，功能仍在逐卡开发。文件范围及 W3 对账见 `docs/editor-gap-matrix.md` 和 `EDITOR_L178.md`；继续保护 L184 通知、受限可见和治理代码。
- 依据：W0-05 读取 CC98 固定版本工具栏、选区和分组表情源码；核对 Discourse Math Markdown/KaTeX、FoF Upload 类型规则和 emoji-mart 数据分离；未复制上述源码或第三方表情。项目书原稿中与用户 20 MB、多格式、媒体和回复可见的直接要求冲突之处，以用户要求为准。
- 验收：编辑器、附件、公式、预览、引用及权限专项 101 passed；Chromium 1100px/390px 的中文选区、全文预览、返回编辑、刷新恢复通过，见 W0-05 的脚本、截图和隔离库。已有 492 项全站回归是当前代码基线，不代表所有编辑器要求完成。
- 遗留：当前引用回复成功会回原引用楼，待审引用也可能走同一分支；工具栏在手机首屏过高，未有原创表情、编辑时数学结果及 MathLive。母版未在可访问文件中发现；不能把用户提到的第三方表情系列当原创发布。继续 W1-03/W3-02 联合修复公开/待审回跳。

### W3-02 普通和引用回复（2026-11-29）
- 状态：完成本卡；W1-03 新闻车道回链仍待 L182。引用编辑页显示作者、时间和当前楼层窗口链接；普通与引用回复公开后均定位新楼，待审核回个人投稿。原楼撤下或更正时重验，错误保留正文；非法楼号返回 422 而非异常。
- 依据：固定版本 `Forum@d25e2e41` 的 `Components/UbbEditor` 和楼层回复入口；沿用本站楼层窗口、引用版本和回执。未复制上游代码。
- 验证：新增引用公开/待审、幂等、非法楼号及原楼撤下/更正测试；Chromium 与 Firefox 在 1100px/390px 走通引用、公开落点和待审落点，脚本 `docs/worklog/l184/editor-flow-acceptance.js`。模拟宽度不是手机真机。

### W3-03/04 格式、公式与预览（2026-11-29，部分完成）
- 工具栏在 390px 从原有多行大按钮收紧到约 89px；格式、公式、媒体分组支持键盘与 Esc，新增能处理选区中反引号的代码格式。桌面约 50px；测量于隔离 Chromium 页面，并非 CC98 对照。
- 编辑时以 450ms 防抖调用同一预览接口，只从结构化结果重建公式节点并使用既有 KaTeX；输入法组合中停止旧结果。最多展示最近 20 个公式，整篇预览不受此限制；错误保留源码。Chromium/Firefox 两种宽度检查代码、金额、合法公式、错误提示、选区、撤销重做、全文预览与刷新恢复；真实中文输入法及历史/长公式边界仍须验收。
- 按需加载本地 MathLive 0.111.2 数学键盘，MIT，来源、npm 完整性、字体许可和重命名原因记在 `site_app/static/vendor/mathlive/README-community.md`；仅主动点击加载，失败仍可键入 LaTeX 并重试。Chromium 桌面及 390px 模拟触屏检查按键、插入光标、撤销和加载失败重试；不是手机真机检查。脚本 `math-keyboard-browser.js`、`math-keyboard-retry.js`，截图 `math-keyboard-390.png`。
- 固定样例为行内分数加根号、块级积分；本机 Chromium 158.0.8127.37、隔离 18996、本地服务、每宽度 5 次，从自动化填入到两个公式节点显示（包含 450ms 防抖、浏览器调度和请求）：1100px 为 556/475/468/472/467ms；390px 为 561/470/476/489/467ms。脚本 `docs/worklog/l184/formula-timing.js`。不是纯 KaTeX 耗时、性能承诺或跨站对比。
- 尝试在同机 Chromium 打开 `https://www.cc98.org/` 时网络超时，无法取得同条件 CC98 编辑器对比；不可把本机时间当作 CC98 比较结果。

### W3-05/06 附件、草稿与回执（2026-11-29，部分完成）
- 附件可选择、粘贴或拖到正文；桌面和 390px 通过浏览器合成粘贴/拖放事件、注入上传失败、重试、移除、刷新恢复、发表和下载。实际系统剪贴板/真机仍待验；脚本 `docs/worklog/l184/attachment-flow.js`。
- 使用可复现脚本 `make-attachment-samples.py` 生成包含中文段落和表格的 DOCX、含公式的 TEX 和可打开 PDF；桌面 Chromium 实测 PDF 在浏览器内置阅读器显示，DOCX/TEX 均触发下载。截图 `pdf-browser.png`；未实现 DOCX/TEX 网页预览，也未评估复杂公式、嵌入对象和排版保真。
- 提交结果不明时重新打开编辑页会查本站私有 intent 回执，显示已公开或待审，未找到或请求失败仍保留草稿。回执无正文摘要，无法确认本机文本与历史提交完全一致，故不自动清除，避免误删；浏览器验证请求中断、切换账号和恢复，见 `draft-receipt.js`。提交期间实际断网和多标签竞争仍待验。

### W3-05 附件旧库升级补充（2026-11-29，部分完成）
- 范围：L184-F 的 `site_app/db.py` 附件升级保护、`tests/test_attachment_migration_safety.py` 与本卡审计/浏览器证据。使用只读 `community-local-baseline@7db30a2c172f414d4fcb95c7d9b2a6fa90bf2709` 的实际旧代码生成隔离旧库，不修改基线或正式数据。
- 复现两项迁移问题：暂存表仅增加新字段但仍保留旧大小约束时，原实现误判升级完成，3 MiB 上传返回 500；旧表有未知自定义 `CHECK` 时原重建会静默丢弃约束。现只自动迁移已核对的旧表定义；当前表结构不完整或旧表包含未知定义时明确停止并保留附件数据。定义比较忽略 SQL 排版和简单标识符引号，但保留字符串字面值；即使语义等价，未识别的自定义定义也会要求人工核对，不自动改写。
- `attachment-upgrade-audit.py` 可重跑旧代码建库、复制、升级两次和旧代码回退演练；成功运行的隔离目录 `%TEMP%/community-l184-attachment-audit-veasiuj4/`。原有 PNG/PDF 的名称、MIME、字节 SHA-256 与暂存内容保留，完整性检查和外键检查通过；升级后恰好 20 MiB 文本暂存、发表、下载和 SHA-256 一致。
- 回退限制有实际复现：当前版本访客读取回复后可见附件返回 404，作者 200；将升级库复制后启动旧代码，访客读取同一附件为 **200**，且旧响应缺少新下载处置头。**不能以结构可读为由直接回退旧代码**；正式升级、回退、跨端和已有附件迁移仍未验收或部署。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_attachment_migration_safety.py tests/test_file_uploads.py tests/test_public_attachments.py tests/test_reply_visible.py tests/test_notification_inbox.py`，46 passed，1 项既有依赖弃用提示；覆盖不完整结构拒绝、自定义约束保留、并发升级、字节保留及权限。Chromium 1100px/390px 用上述升级隔离库检查旧图片入口、PDF inline 响应、实际下载 20 MiB 文件及访客/作者附件权限；脚本 `attachment-upgrade-browser.js`，截图 `attachment-upgrade-{1100,390}.png`。不是手机真机或正式库演练。
- 用作者 Hadrien Mary 按 CC BY-SA 4.0 发布的实际论文 DOCX（12,971,095 字节）及 TEX 分别在两种宽度通过编辑器上传、发表和下载；独立 Pandoc 试验中 DOCX 的 130 个公式节点和 63 张内嵌图可加载，单独 TEX 的 63 张引用图缺失。仅作加载数量检查，非保真或安全证明，未接入站内预览。固定版本、许可、哈希、命令和局限见 `docs/real-document-preview-assessment.md`，浏览器脚本 `real-documents-browser.js`。

### W3-08 表情与媒体（2026-11-29，部分完成）
- 两张新生成的原创透明母版已拆成 18 张独立 PNG，稳定 ID、中文名称、替代文字、AI 生成署名及清单见 `docs/emoji-assets.md`。明确：不是任务中未找到的两张指定母版，也未复制用户提及的第三方角色。浅/深背景 48px 样张 `emoji-review-light-dark.png`；透明度及留白有自动检查。
- 新增按需加载的分组面板、键盘选组和选择、光标插入、撤销重做；正文储存稳定 ID，服务端预览及已发布内容共用图片渲染，API 用既有 `text` 类型提供中文替代并附 ID，旧小程序模型模拟测试可读。Chromium/Firefox 的 1100px/390px 检查 `emoji-browser.js`；真机和 App 尚未联验。GIF 类型在清单和面板支持，尚未提供 GIF 样例做动态实测。
- `media-browser.js` 检查 B 站 BV 第 2 P、AV 默认第 1 P、发表与预览及原站链接。首次验证发现按钮点击后仍请求暂停；现改为用户主动点击后才创建 iframe 并请求播放，两宽度 Chromium 的 B 站页面均返回 200、视频时间推进至 1 秒以上，原站链接保留。外站播放受浏览器、网络和视频权限影响；其他音视频链接及手机真机仍需测。

### W3-07 用户候选（2026-11-29，部分完成）
- 核对 `Forum@d25e2e41/Components/UbbEditor/components/index.tsx`：在光标前识别 `@` 词、300ms 防抖、过期响应丢弃和键盘选择；本站自行实现并沿用 Markdown。未复制源码。
- 新增登录态 `/api/v1/user-suggestions?q=`，最长 40 字、最多 8 条，只输出公开昵称和用户名；过滤本人、已关闭账号和双向屏蔽，私有 no-store，参数化查询并转义通配符。单独路径避免占用合法用户名 `suggestions` 的公开资料 API。
- 编辑器 300ms 防抖，支持方向键、Enter、Esc、无结果、请求失败和旧响应丢弃；选中后写入 `[@handle](/users/handle)`，不在代码或邮箱中触发。Chromium/Firefox 的 1100px/390px 已验键盘、撤销、候选乱序、邮箱、代码及合成 composition 事件；真实中文输入法、移动设备尚未验。脚本 `mention-browser.js`，权限自动测试 `tests/test_mention_candidates.py`。
- 原本仅插入公开主页链接；后续 W5-08 已接通公开发布后的提及通知，规则及限制见下方回执。

### W3-09 回复后可见（2026-11-29，部分完成）
- 独立库 `%TEMP%/community-l184-visibility-v1.sqlite` 以 1100px/390px 的浏览器会话验证访客、未回复者、待审回复者、作者、站务、已公开回复者；检查正文、API、系统引用和附件，站务撤下唯一公开回复后立即重新锁定。脚本 `reply-visible-matrix.js`；待审记录为隔离库夹具，公开回复与站务撤下走真实网页操作。
- 现有回复可见、搜索、引用及附件自动回归继续通过；小程序/App 真实登录态和设备、通知边界仍未完整验收，不能据此标记全平台完成。

### W5-06 续接：待审回复公开与通知（2026-11-29）
- 已补站务待审回复队列、待审附件私有查看和“通过并公开”入口；作者在“我的发表”可看本人待审源码及附件，不能读取隐藏主题的标题或附件。队列每页最多 50 条；当前只支持通过，退回修改和拒绝仍未实现。
- 通过操作在同一 `BEGIN IMMEDIATE` 事务重核站务角色、会话保护、主题公开/锁定、作者状态、楼层版本和引用原楼版本与可见范围；记录审核动作和旧源码版本，公开回复、更新计数与活动、发送本人结果和去重回复通知原子提交。无可信原楼版本的旧待审引用无法自动通过，需要人工核对。通知构建失败会全部回滚，防止“已公开但漏通知”。
- 新增 `reply_review_actions`，同名表结构不兼容时终止升级并保留原数据；不假定旧服务回退后仍能正确处理新审核记录。附件下载只允许待审作者或当前站务，父主题隐藏后立即失效；通过后由公开附件规则处理。
- `tests/test_pending_reply_review.py` 覆盖重复提交、权限、锁帖、隐藏、作者关闭、引用变更、通知失败回滚、迁移冲突与附件授权；`pending-review-browser.js` 在隔离库 `%TEMP%/community-l184-review-v3.sqlite`、Chromium 1100px/390px 验待审私有、作者及站务看附件、审核公开、回复后可见解锁和主题作者通知。无正式数据、部署及真机。

### W3-10 写作流程阶段联验（2026-11-29，部分完成）
- `writing-journey.js` 在上述独立库分别以桌面与 390px 浏览器，完成同一条中文引用回复：查看原楼作者/时间、键入行内和块级公式、插入圆规猫、选择 PDF、刷新恢复正文和附件、整篇预览、发表至新楼、读取 PDF inline 响应及点击 B 站第 2 P；两种宽度视频时间均推进。截图 `writing-journey-{1100,390}.png`。PDF 真正显示另见 `pdf-browser.png`；尺寸模拟不是手机真机。
- `formula-copy.js` 另以 Chromium 两种宽度对已发表公式点击“复制 LaTeX”并读取剪贴板核对原文，剪贴板不可用时回退显示源码供手动选择；`math-security.js` 验证恶意公式链接不创建可执行链接、递归宏受限并保留源码。
- 真实输入法/设备、不同网络、App/小程序真实跨端、DOCX/TEX 网页预览评估拓展、GIF 表情和 CC98 同条件性能对比仍未完成；不能把这一阶段的浏览器联验当成最终全部验收。

### W1-05 列表返回定位与楼层复制（2026-11-29，部分完成）
- 范围：L184-R 的 `static/list-more.js`、`static/floor-copy.js`、`static/discussion-window.css`、`templates/discussion.html` 和浏览器证据；W1-03 的回复及楼层链接已验，新闻回链前置仍待 L182，故本卡暂列部分完成。
- CC98 参考：`CC98-PWA@48a97c01/src/router/index.tsx` 第 10–50、70–104 行及 `src/hooks/useInfList.ts` 第 31–59 行；核对路由滚动状态和增量列表后，本站自行实现并复用原列表 API，没有复制代码。
- 原状可复现：搜索加载 40 条后进楼再返回，1100px 由 y=1633/40 条变成 y=590/20 条，390px 由 y=1860/40 条变成 y=816/20 条。现在每个历史条目只记录列表地址、加载页数与滚动坐标，不存正文；返回时重新逐页请求并核对当前公开性，用户交互可中止恢复；快照过期显示重新查询。浏览器恢复缓存页面时先隐藏旧列表并重新请求。
- 原生楼层链接保留；脚本增加复制按钮，剪贴板被拒时显示已选中的链接供手动复制。浏览器不可用脚本时原链接仍可访问。
- 自动检查：`node --check` 两个脚本通过；楼层窗口、搜索、专题和讨论列表回归 36 passed、1 项现有依赖弃用提示。既有增量列表浏览器脚本覆盖三类列表、失败重试、重复点击、筛选取消、空页和过期恢复均通过。
- 隔离库 `%TEMP%/community-l184-scroll-v1.sqlite`：Chromium 和 Firefox 在 1100px/390px 走搜索→楼层→返回，40 条及加载至末页 43 条均恢复，位置一致，独立标签不互相改变；模拟浏览器缓存恢复时重新核验，模拟 409 给出重新查询。Chromium 两宽度另用站务实际撤下后验证不重现该主题，并实测系统剪贴板读写；两浏览器模拟剪贴板成功/拒绝、键盘及无 JS 链接通过。脚本 `scroll-baseline.js`、`scroll-copy-browser.js`、`scroll-revalidation-browser.js`，截图 `scroll-restored-*`、`floor-copy-*`；手工触发的缓存生命周期不是各浏览器真实缓存策略的完整验收。
- 遗留：W1-03 新闻回链、真实设备及断网/多次历史导航更广泛验收待续；未部署。

### W5-02 本人中心导航（2026-11-29，部分完成）
- 范围：L184-A 的 `templates/account.html`、`static/account.css`、`tests/test_account_navigation.py` 及本卡浏览器记录；不改账号权限、登录流程或其他车道。W5-01 已有隔离登录及回跳，真实 SMTP 和注册政策仍未验收，故本卡暂列部分完成。
- CC98 参考：`Forum@d25e2e41` 的 `Components/UserCenter/Navigation.tsx` 第 45–120 行和 `ExactProfile.tsx` 第 32–83 行；参考资料、发表、收藏和关注的导航组织，沿用本站真实功能与视觉，未复制上游代码。
- 原入口已有资料、发表、收藏、关注、通知、举报、申诉和账号等功能；重新按内容、消息与反馈、资料与账号分组，保留各能力及编辑角色条件。原“发表主题”固定链接数论专题，改为选择专题后进入该专题发帖；仅演示模式且非校园试用时显示演示邮件说明，避免对真实邮件环境作错误断言。
- `uv run --locked --no-sync pytest -q tests/test_account_navigation.py tests/test_html_flow.py tests/test_following_feed.py tests/test_bookmarks_list.py tests/test_w17_account.py`：31 passed，1 项依赖弃用提示；覆盖本人/访客、普通及档案编辑者、全部页面入口、未验证账号、重命名专题和试用环境提示。
- 独立 `%TEMP%/community-l184-account-v1.sqlite`、Chromium 1100px/390px：关闭 JS 时访问全部 14 个普通账号入口、登录回跳、选择专题进入编辑器及退出均通过；启用 JS 时档案编辑入口键盘激活通过，未发现水平溢出。脚本 `docs/worklog/l184/account-navigation-browser.js`，截图 `account-navigation-{1100,390}.png`；尺寸模拟不代表真实手机。
- 遗留：完整卡仍依赖 W5-01 真实邮件和登录环境；W5-03/04/05 的公开资料、头像和最近阅读另卡核验。未部署。

### W5-03 公开资料与贡献（2026-11-29，部分完成）
- 范围：L184-P 的 `site_app/writes.py` 公开资料网页、`site_app/db.py` 楼层作者索引、`templates/user.html`、`static/user-profile.css`、`tests/test_public_profile_web.py` 和浏览器证据。W5-02 已有本人入口；W5-01 真实邮件与 W1-03 新闻回链前置仍待完成，故本卡暂列部分完成。
- CC98 参考：`Forum@d25e2e41/Components/UserCenter/User/Profile.tsx` 第 119–205 行及关注状态变化；本站只展示已有公开昵称、简介、研究方向、公开等级和校内标识，不复制代码或推测上游私有字段。
- 本站网页按楼层 ID 倒序每页 20 条列公开主题与回复，以既有 `floor_path` 定位原楼；翻页每次重新检查楼层、主题和专题公开状态，不展示正文或受限片段。头像使用昵称首字的站内默认图形；本人显示资料编辑，访客与他人沿用原关注权限。旧 `/api/v1/users/{handle}` 字段与主题贡献语义不变。
- 自动检查：公开资料、撤下、关注、账号专项 30 passed；索引、楼层窗口和读取回归 45 passed，均有 1 项已有测试客户端依赖弃用提示。隔离库重复初始化两次后完整性为 `ok`；查询计划使用 `posts_public_author_id`；不代表正式库已迁移或回退已验证。
- 浏览器：`%TEMP%/community-l184-profile-v1.sqlite` 中 51 条可见楼层分 3 页，Chromium 1100px/390px 无 JS 翻页无重复、不展示待审/撤下楼或受限正文，实际跳至 2144 楼；启用 JS 后本人编辑入口和站务关注/取消通过。脚本 `seed-profile-browser.py`、`public-profile-browser.js`，截图 `public-profile-{1100,390}.png`；尺寸模拟不代表手机真机。
- 遗留：真实设备、正式旧库升级/回退和外部前置仍待验收；未部署。

### W5-04 资料修改与默认头像（2026-11-29，部分完成）
- 范围：L184-E 的 `site_app/writes.py` 资料接口/表单、`templates/profile.html`、`static/profile-settings.css`、`tests/test_profile_settings.py`、`tests/test_w17_account.py` 中原有资料表单提交，以及浏览器证据；默认头像来自 W5-03，不新增头像上传或其他车道存储。
- CC98 参考：`Forum@d25e2e41/Components/UserCenter/Config.tsx` 第 69–96、133–206 行及 `CC98-PWA@48a97c01/src/pages/UserCenter/Edit/index.tsx` 第 57–90 行，核对初值、提交、加载与失败反馈；本站保留已有昵称、简介、研究方向和校内标识，不复制上游代码。
- 发现原表单与 Cookie 资料 API 没有当前会话 CSRF 校验，旧页面切换账号后可能提交到新账号。现表单携带当前会话令牌，换号或失效先拒绝并保留字段，显示核对账号提示；未登录时保留输入供复制但不提供保存按钮。验证失败同样保留输入。Cookie `PUT /api/v1/me` 现在要求 `X-CSRF-Token`，Bearer 接口不变：这是 Cookie 调用约定的安全收紧，已有 Cookie 集成需补令牌；未证明所有外部客户端已适配。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_profile_settings.py tests/test_w17_account.py tests/test_account_navigation.py tests/test_public_profile_web.py tests/test_html_flow.py tests/test_writing_csrf.py`，52 passed，1 项既有依赖弃用提示；覆盖缺失/错误令牌、换号、失败保存、未登录、Cookie 和 Bearer。
- 浏览器：独立 `%TEMP%/community-l184-settings-v1.sqlite`，Chromium 1100px/390px 关闭 JS，实际完成空昵称校验、双标签换号拒绝、保留输入、核对后主动重试并确认只改变当前账号。脚本 `profile-settings-browser.js`，截图 `profile-settings-{1100,390}.png`；非手机真机。
- 遗留：头像上传、裁剪与存储尚未接入；外部 Cookie 客户端、App 和小程序实际联验以及真实设备待验，未部署。

### W5-05 最近阅读第一阶段（2026-11-29，部分完成）
- 范围：L184-H 的 `writes.py` 最近阅读可见性解析、`templates/account.html`、`templates/discussion.html`、`static/recent-reading.js`、`static/account.css`、`tests/test_recent_reading.py` 和浏览器证据。外观续接见下；真实设备等尚未完成，本卡不标完成。
- CC98 参考：`CC98-PWA@48a97c01/src/models/history.ts` 第 5–45 行，核对最近访问去重、50 条上限和清理；本站按项目书改用当前标签页 `sessionStorage`，只存主题 ID、楼号、时间，不缓存标题、正文或附件。登录账号分键；访客不记录。浏览器恢复先前关闭标签或从现有标签打开新窗口时可能按浏览器规则恢复/复制会话存储，不能保证关闭标签一定清除，页面提供清空入口。
- 本人页以受限大小的 `POST /api/v1/me/recent-reading/resolve` 批量重核主题、专题和楼层当前公开状态，再生成可跳转楼层链接；服务器不保存访问历史。用户滚动后记录当前可见楼层，同一主题只保留最近一条。登出或跨标签换号时旧页面清空展示，失效、网络故障和存储不可用有提示；网络故障时仍可清空本地记录。浏览器缓存恢复前隐藏旧列表并重新核验。
- 自动检查：最近阅读、账号、公开资料、楼层窗口和回复权限专项 53 passed，1 项既有依赖弃用提示；`node --check site_app/static/recent-reading.js` 通过。覆盖访客、非法/超长请求、撤楼、隐藏专题和无正文返回。
- Chromium 和 Firefox 1100px/390px 实测：记录只含 ID/楼号/时间并最多 50 条，用户滚动至第 4 楼后更新楼号；独立新标签为空，真实站务撤楼后隐藏、恢复后重新可见；跨标签换号清除旧列表，离线可清空，存储禁用有反馈。原生无 JS 个人中心仍可访问其他 14 个入口；脚本 `recent-reading-browser.js`，截图 `recent-reading-{1100,390}.png` 和 Firefox 对应图。不是移动真机。
- 遗留：真实设备及浏览器会话恢复差异仍待验；未部署。

### W5-05 外观与页头隐私续接（2026-11-29，部分完成）
- 范围：L184-T 的 `templates/base.html`、`templates/account.html`、`static/appearance.js`、`static/appearance.css` 和 `static/site.css` 中公式预览宽度；未改 L183 问题库或 L182 新闻文件。CC98 参考 `CC98-PWA@48a97c01/src/models/setting.ts` 第 30–65 行及 `src/pages/Setting/index.tsx`，核对跟随系统、本地保存和模式切换；本站自行实现。
- 外观可选跟随系统、亮色、暗色，设置保存在本浏览器并跨标签同步；存储不可用时仅当前页面生效并提示。无 JS 时保留原有亮色页面，设置控件禁用并说明。可选隐藏页头昵称和未读数，屏幕阅读器标签同步变为“我的”和“通知”；这只遮挡页头显示，不更改登录、后台权限或其他页面内容。
- 验收中发现长公式将 390px 编辑表单撑至 939px；给实时公式、整篇预览及数学键盘容器设置可收缩宽度后，两个预览的公式内容均在自身区域横向滚动，页面不横向溢出。固定样例 Chromium 为公式内容宽 905px、区域宽 366/367px；Firefox 为 905px、区域宽 367px。
- 自动检查：外观、近期阅读、本人中心及讨论窗口专项 31 passed、1 项现有依赖弃用提示，两个脚本 `node --check` 通过。Chromium/Firefox 1100px/390px 验跟随系统变化、手动选择与重载/跨标签同步、页头隐私和存储禁用；检查首页、新闻、专题、讨论列表、搜索、通知、公开问题、讨论及编辑器，选定文字/按钮对比度不低于 4.5:1，键盘焦点可见，长公式及整篇预览不撑宽。脚本 `appearance-browser.js`，截图 `appearance-{account,light,discussion,problem,editor}-*`；不是全站所有内容或真实手机的可访问性验收。
- 遗留：真实设备、全部动态内容与用户自定义颜色在暗色下的对比仍待验；W5-01 真实邮件前置未完成，本卡保持部分完成。未部署。

### W5-07/08 通知收件箱与提及（2026-11-29，部分完成）
- 网页支持回复、提及、审核、系统及未读筛选，30 条游标分页；通知、未读数和已读操作使用相同的当前可见性与屏蔽过滤。旧 API 默认字段不变，显式参数才返回类型和目标状态；`/api/v1/me/notifications/summary` 返回本人未读数。网页和 Cookie 已读 POST 现在需要会话 CSRF，Bearer 客户端保持原接口。
- 顶栏服务端输出初始计数，页面可见时每分钟及聚焦刷新；标读、登录、退出在同一浏览器跨标签只广播刷新信号，换号或退出后旧页面清除计数并停止定时请求。Chromium 1100px/390px 通过筛选、标读回楼、跨标签同步；390px 无脚本筛选及标读、换号检查通过。脚本 `notification-browser.js`、`notification-switch.js`。
- 公开的主题或回复在发布事务内解析 `@handle` 及本站用户链接；仅处理前 50 个不同用户名，排除本人、关闭账号、双向屏蔽、代码、公式与回复后可见区域，重复提及和回复/提及同收件人去重。待审通过后才通知；更正不新增提及，移除或隐藏的旧提及保留记录但从收件箱及未读数隐藏。`mention-notification-browser.js` 在两种宽度走通公开提及、同人回复去重、隐藏区不通知与待审通过后通知；回滚、闭号和屏蔽覆盖见 `tests/test_mention_notifications.py`。
- 小程序旧联验原先要求撤楼通知仍在，和本站现行隐私过滤不符；只修改 `community-mobile/miniprogram/test/participate.test.js` 这一断言为不可见，保留原有已读、旧链接及撤楼页面检查。`UV_NO_SYNC=1` 的隔离联验 1 passed，相关小程序模拟 23 passed；未改小程序业务代码，不代表微信或 App 真机。
- 自动检查：通知收件箱相关专项 38 passed；提及、收件箱、发布通知、待审审核及更正联合专项 50 passed。
- 遗留：邮件、实时推送、移动真机及普通待审回复退回/拒绝尚未完成；未部署。跨端撤楼通知的“隐藏”策略与项目书提到的通用不可用提示存在差异，保留现有更严格过滤，后续需统一产品契约后再变更。

### W7 隔离回退安全边界预研（2026-11-29，前置未完成）
- L184-B 不领取完整 W7 发布卡；使用 `docs/worklog/l184/rollback-isolation-audit.py` 在新建临时目录中调用冻结旧版建库，复制并升级后由新版真实发布一条含 `[replyview]` 的回复和 TEX。新版访客 API 不显示秘密、附件 404，作者可读取附件。
- 旧版直接读取升级后的同一数据库时，旧 API 的 `sourceMarkdown` 暴露受限正文，附件返回 200；这比先前只确认附件泄露的结论更严重。旧版读取升级前的独立快照时，新回复 `targetState=missing`、附件 404。升级后完整库另用 SQLite backup 保全，并核对受限正文、附件 SHA-256 和完整性；此次数据在 `%TEMP%/community-l184-rollback-isolation-qfo_hv4d/`，仅合成数据。
- 后续用新增引用样例重跑，确认旧版直连新库时，网页正文与系统生成的引用摘录也泄露；新版访客引用摘录被隐藏。独立旧快照不包含新回复及引用，升级后副本保留两者；本次重跑为 `%TEMP%/community-l184-rollback-isolation-qfyda435/`。
- 新增 `docs/rollback-boundaries.md` 记录隔离快照方案的条件：旧快照不会自动包含升级后的写入，回退期间继续写入会产生分叉；目前没有已验证的只读隔离机制或双向合并工具，因此不能宣布生产回退安全，更不能用旧版直连新库。实验使用 FastAPI 测试客户端，并未操作任何正式库、生产流量或服务器。

### W3 上传与待确认草稿恢复续接（2026-11-29，部分完成）
- L184-U 修复两项经隔离浏览器复现的问题：上传失败或回执丢失后刷新，正文虽保留但待处理附件消失；上一条提交结果未确认时直接写新稿，旧稿会被覆盖。沿用统一主题/普通回复/引用回复编辑器，不改 App。
- 附件只把文件名、大小和随机上传请求标识与当前账号、操作及引用楼层对应的本机草稿一起保存，不保存文件字节。刷新后要求重新选择同名同大小的原文件或移除；未处理前阻止提交。重试沿用原标识，服务端按内容哈希拒绝同名同大小但不同内容，避免将已接收的旧文件误当新文件。无法识别的本地记录也会阻止提交，直到主动移除。
- 待确认提交与当前草稿分开保存，可保留多条待确认稿并逐条选择、恢复或移除；恢复会替换当前非空编辑内容时先请求确认，上传进行中不能切换。兼容旧版单条草稿，切换时重新绑定附件列表；原有公开/待审回执查询仍保留，不根据没有内容摘要的回执自动删除草稿。
- `pending-upload-browser.js`、`pending-upload-boundaries.js`、`uncertain-draft-browser.js`、`draft-migration-browser.js`、`draft-receipt-current.js` 在 Chromium/Firefox 的桌面和 390px 隔离浏览器覆盖上传回执丢失、刷新、错误文件、同一标识重试、换号、主题/引用回复、损坏记录、多个待确认提交、取消覆盖、旧格式迁移和上传中禁止切换；成功后真实发布并下载核对字节。截图 `pending-upload-*`、`uncertain-drafts-*`。原生手机、真实中文输入法和存储不可用时的完整流程未验。
- 追加损坏的已上传附件记录检查：保留原始记录并阻止提交及添加文件，只有主动移除后才清空；主题 1100px、引用回复 390px 均在两种浏览器通过。`draft-metadata-browser.js` 验证正文为空但问题编号或引用片段已修改时，恢复旧稿会先确认，取消不会覆盖。`attachment-flow-current.js` 在 Chromium 的 1100px/390px 再验合成粘贴、拖放、上传失败重试、刷新及发表下载；不代表真实移动剪贴板。
- 网页全量 `uv run --locked --no-sync pytest -q`：555 passed、1 条依赖弃用提示、355.84 秒；全量运行覆盖草稿分离版本，最后的前端损坏记录及元数据保护另由上述浏览器用例验证，两个 JS 文件通过 `node --check`。
- 限制：重新选择文件是浏览器安全模型下的必要步骤，不会自动恢复文件内容。若上传已到达服务端但回执丢失，用户直接移除本地记录时无法确定服务端文件 ID，该暂存可能占用额度至过期；重选原文件重试成功后可正常移除。成功回执仍无正文摘要，无法自动判定草稿与已发表内容完全一致。

### W3 浏览器存储异常续验（2026-11-29，部分完成）
- L184-V 先以隔离浏览器复现：禁用本地存储时页面已有提示，但提交会直接离开，失败或丢失响应时无法恢复刚写的内容。现在仅当本机保存失败时，发表前提示先复制正文，用户取消则保留编辑框；用户仍可明确选择继续提交。存储可用时没有额外确认。
- `draft-storage-browser.js` 使用 `%TEMP%/community-l184-storage-v1.sqlite` 和 18978 隔离服务，在 Chromium/Firefox 各 1100px/390px 分别模拟读取失败、输入时写入失败及提交瞬间写入失败；均检查提示、取消时没有提交且正文仍在，以及明确继续时可发请求。`uncertain-draft-browser.js` 另在 Chromium 两宽度复验正常提交和多稿恢复；`node --check` 通过。
- `draft-script-load-browser.js` 另验双浏览器两宽度：禁用 JS 或拦截草稿脚本时，页面提示自动保存尚未启用；正常加载后编辑才显示已保存。脚本不可用时无法自动保存，此处只纠正提示，不声称可以恢复。
- 模拟故障并不代表全部浏览器隐私模式；存储不可用时刷新或用户选择继续发表后仍无法保证本机恢复，真实手机及系统输入法也未验。网页全量 555 passed 的记录早于此处最后的前端判断，以上浏览器测试是本次最终代码验证。

### W3 代码围栏与公式兼容（2026-11-29，部分完成）
- L184-W 复现 Windows CRLF、`c++` 语言名、波浪线或四反引号围栏以及多反引号行内代码不能正确隔离公式符号。正文投影先统一换行，使用带相同字符、长度至少相同的围栏识别代码；未闭合围栏按代码延续至末尾，空行保留，原始 `sourceMarkdown` 不改。未闭合行内反引号不会吞掉之后的围栏。仍非完整 CommonMark 块解析器。
- 参考 CC98 固定版本的 [UbbEditor 源码](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx) 核对源码/预览切换，并对照 [CommonMark 围栏规则](https://spec.commonmark.org/0.31.2/#fenced-code-blocks)；本站沿用已有 Markdown 和结构化 `code` 投影，没有复制第三方代码。代码变更仅涉及 `site_app/textutil.py`，语法见 `docs/editor-syntax.md`。
- Chromium/Firefox 各 1100px/390px 使用隔离库 `%TEMP%/community-l184-fence-v1.sqlite` 验证中文、C++/TEX 代码、行内公式的整篇预览、发表和 API；浏览器表单会规范化换行，独立测试另核对 CRLF API 原文与预览投影及回复后可见。脚本 `fence-browser.js`，截图 `fence-{chromium,firefox}-{1100,390}.png`。
- 现有小程序 `read_model.js` 读取隔离 API 得到两块原样代码及独立公式，`fence-mini-compat.cjs`；原 Flutter 工程只读复制到 `%TEMP%/community-l184-fence-flutter-v1`，依赖锁与原工程哈希一致，原组件接同样的 API 块后两种宽度 2 项通过。首轮组件测试把页面两个位置的正文都算入，限定目标楼层后通过；这些不是微信/App 真机测试，L169 工程未改。
- 旧基线建成的 23 条公开合成帖对照未发现解析差异，不能代表真实历史库。接近 50,000 字符的不同长度未闭合反引号固定样例，首次正则实现约 0.4 秒；改为预配对后本机约 0.008 秒，非并发压力或性能承诺。专项 73 passed；最终全站 `uv run --locked --no-sync pytest -q` 为 566 passed，1 条既有依赖弃用提示，366.49 秒。隔离服务 18977 和本次两浏览器已关闭。

### W3 CC98 直连与访客入口复查（2026-11-29，部分完成）
- L184-AG 复核网络：Windows 系统代理处于启用状态，独立命令行直连的 CC98 首页返回 200；先前隔离浏览器使用默认代理时导航超时。使用 `cc98-direct-browser.json` 在本次独立 Chromium 启动参数中禁用代理，`cc98-direct-firefox.json` 为本次独立 Firefox 指定直连；没有修改系统代理或现有浏览器配置。两个浏览器的首页现在均能返回 200 并显示论坛首页，支持代理配置导致先前差异的判断，但未诊断代理本身。
- `cc98-guest-direct.js` 在 Chromium 159.0.8154.6 和 Firefox 159.0 的 1100px/390px 新上下文只读打开首页及首页公开入口链接 `/topic/4970959`；四组均显示“您当前未登录”，该主题页面没有 textarea 或 contenteditable。截图 `cc98-guest-{chromium,firefox}-{1100,390}.png`；本轮未登录、未触碰其他浏览器会话、未发表。该结果只证明所测主题的访客入口需要登录，不能推断全部页面。
- 浏览器网络障碍已在独立直连设置下绕开，但仍没有可用登录态打开 CC98 编辑器；因此没有同设备、浏览器、网络和缓存条件下的打开、输入、表情和预览对照数据。本站单独的固定样例见 L184-AD/AE，不能当作跨站对比。

### W3 CC98 在线对照可达性复查（2026-11-29，未完成）
- L184-Z 只读、无登录：本机 DNS 将 `www.cc98.org` 解析到私网地址，命令行 IPv4 HTTPS 首页返回 200；但隔离 Chromium、Firefox 及安装版 Chrome 对该地址的浏览器导航分别超时。Chromium/Firefox 在同一隔离浏览器能打开 `example.com`；尝试只等待导航提交也未收到 CC98 主文档响应。脚本 `cc98-connectivity.js`、`cc98-navigation-stage.js`，三个独立浏览器已关闭。
- 因无法打开 CC98 页面，未观察到登录状态或编辑器入口，更没有相同设备、浏览器、网络及缓存条件的性能数据。命令行首页请求与本站编辑器结果不能构成对比；原因尚未确定，不将 HTTP 200 当成浏览器验收。需要浏览器网络可达后再按同条件测量。

### W3 Markdown 表格（2026-11-29，部分完成）
- L184-AA 参考 CC98 `Forum@d25e2e41` 的 UBB 编辑器/表格族和 [GFM 表格规则](https://github.github.com/gfm/#tables-extension-)，沿用工程原有 [markdown-it-py 4.3.0](https://github.com/executablebooks/markdown-it-py/tree/v4.3.0)（[MIT 许可](https://github.com/executablebooks/markdown-it-py/blob/v4.3.0/LICENSE)，锁文件已存在）识别表格，无新增依赖或复制上游源码。支持工具栏插入、表头/数据、列对齐、转义竖线、行内格式/公式和回复后可见；块公式紧接表格时仍按公式解析，围栏代码中的表格标记不当作表格。
- 阅读 API 仍输出原有 `paragraph` 与原有 inline 类型，只为表格行添加 `table` 元数据和可读的 ` | ` 分隔文本；网页据元数据渲染表头和可键盘聚焦的横向滚动区域。旧版小程序/App 按文本行回退而非渲染网格。按行数与表头分隔符保守估计超过 8192 时回退普通段落；本阶段原按 GFM 忽略多余单元格，后来由 L184-AB 改为回退普通段落，详见下方记录。
- `table-browser.js` 在 Chromium/Firefox 各 1100px/390px 实测键盘插入、保留选区原文、撤销重做、宽表键盘横向滚动、公式和预览/发表一致；访客网页/API 不含受限表格秘密。截图 `table-{chromium,firefox}-{1100,390}.png`；首轮比较在发表页公式渲染前执行导致误报，等待实际 KaTeX 后通过。
- 禁用 JS 后，`table-nojs-browser.js` 在双浏览器两宽度验证表格、原始公式和访客权限，390px 仍可用方向键滚动。首轮测试的 `waitForFunction` 依赖被禁用的页面动画帧而超时，改为短暂等待后直接读滚动位置通过；不代表屏幕阅读器或真实手机。
- `table-mini-compat.cjs` 以隔离网页 API 对现有小程序读取模型核对公开表格行、行内与块公式及访客不可见；原 Flutter 工程只读复制到 `%TEMP%/community-l184-table-flutter-v1`，离线锁文件一致的组件测试两宽度 2 项通过。不代表微信/App 真机或原生表格布局，L169 工程未改。23 条冻结旧版公开合成帖对照未变，真实历史帖待验。
- 极端输入 `table-performance.py` 本机单次样例：30 列、250 行约 0.17 秒，超过估算阈值按文本回退；非压力或性能承诺。最终代码全站 `uv run --locked --no-sync pytest -q` 为 576 passed、1 条既有测试客户端弃用提示，356.76 秒；此全站收集后又扩充待审/站务/解锁/撤回断言与一个金额代码表情用例，最终相关专项 84 passed。隔离服务 18976 和两个本次浏览器已关闭。

### W3 数学键盘与草稿完整性（2026-11-29，部分完成）
- L184-AI 先用 `math-keyboard-draft-diagnostic.js` 在 Chromium/Firefox 各 1100px/390px 复现两个问题：选中“选区”后插入公式会替换该文字；键盘中已输入但尚未插入的 `x` 刷新后消失。参考 CC98 [UbbEditor 固定源码](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx) 保存源码及失焦前选区的做法，沿用本站 MathLive 和原生撤销，没有复制上游代码。
- 数学键盘现在按前向或反向选区的光标端插入行内/块级公式，保留原有选中文字；尚未插入正文的公式纳入同账号、目标、引用楼号和标签页的本机草稿。预览显示有未插入公式的状态，发表时先提示；如果取消会返回编辑，公式仍在。用户明确选择先发表时，未插入公式不进入帖子或表单请求，仍保留在本机待确认稿；已发表后改写并重发同一请求标识会得到 409，保留正文并避免重复，应通过原楼更正补充。禁用的本机字段不会上传；旧草稿缺少该字段时不会继承其他草稿的公式。
- 存储故障补验发现：写入失败后旧逻辑仍可能允许切换待确认稿或其他副本，使屏幕内容与保存状态不一致。现在两种恢复入口在本机存储已判定不可用时均停止切换并提示先复制；`math-keyboard-storage-pending.js` 与 `math-keyboard-multitab-browser.js` 分别验证待确认稿和其他副本，解除故障刷新后可找回最后一次成功保存的正文及公式。故障期间之后新键入的内容仍可能未保存，不能保证刷新恢复。
- `math-keyboard-{draft-browser,failure-browser,multitab-browser,account-browser,targets-browser,submit-browser,load-retry-draft,storage-pending}.js` 使用独立 18966 和 `%TEMP%/community-l184-math-scratch-v1.sqlite`，Chromium/Firefox 在 1100px/390px 实测选区方向、撤销重做、块级公式预览、关闭/刷新、仅含公式的草稿、不同标签、普通回复/引用/主题隔离、账号切换、403 失败及 MathLive 加载失败后重试；检查请求不包含未插入公式，清空键盘后不再拦截发表。键盘点击前等待 250ms 以避开 Chromium 自动化中出现的初始化时序，未验证真实手机或系统中文输入法。状态提示具有 `role=status`，未进行真实屏幕阅读器测试。截图 `math-scratch-{chromium,firefox}-{1100,390}.png` 与 `math-scratch-pending-{chromium,firefox}-{1100,390}.png`。
- 使用独立 18964/18965 临时库及 `*-ai-c.js` / `*-ai-f.js` 浏览器脚本复验旧稿迁移、上传中禁止切换、上传失败重试、附件和正文不串、丢失回执及幂等重试；另在最终存储保护代码下复验原有多标签、损坏记录、存储故障及键盘重试。真实设备、不同浏览器隐私模式及多设备同步仍待验；无新依赖或服务端 API 字段。
- 存储保护代码完成后 `uv run --locked --no-sync pytest -q` 全站 581 passed、1 条既有测试客户端弃用提示，487.15 秒；全站运行期间为新提示增加了 `role=status`，此后相关模板、公式、编辑器、CSRF 和媒体专项 56 passed，双浏览器主流程也复验该语义。自动化的两种宽度不是移动真机或中文输入法验收。

### W3 普通音视频实际播放（2026-11-29，部分完成）
- L184-AH 核对 [CC98 固定版本的编辑器按钮配置](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/buttonConfig.json)：视频、音频以文件地址插入，Bili 提供视频号与默认分 P；本站继续沿用现有扩展标签和浏览器原生播放器，未复制上游代码。
- 使用本机 FFmpeg 的 testsrc2 和 sine 自行生成 3 秒样本：VP8/Opus WebM、H.264/AAC MP4、PCM WAV 和 MP3，文件位于 `docs/worklog/l184/samples/generated-media-ah/`。文件由独立本机 HTTP 服务 18968 提供，网站使用新建隔离库 `%TEMP%/community-l184-media-play-v1.sqlite` 和端口 18967；两端口为不同源，但并非远程 CDN 或公网网络。
- `media-native-playback.js` 在 Chromium 159.0.8154.6 和 Firefox 159.0 各 1100px/390px，经工具栏把四个链接插入光标、整篇预览、返回编辑、发表至新楼；在预览及发表页通过点击原生控制条，四种媒体的播放时间均实际超过 0.2 秒，且开始前未自动播放，原始链接仍在，整页无横向溢出。截图 `native-media-{chromium,firefox}-{1100,390}.png`；Firefox 与 Chromium 的原生控制条位置不同，诊断脚本先确定各自点击位置。这里只证明媒体时间推进及视频画面解码，不代表实测音箱输出。
- 用不存在的本机 MP3 地址分别在预览及发表页触发媒体错误：两浏览器都保留原链接，浏览器报告错误码 4；Firefox 与 Chromium 的 paused 状态不同，不据此推断播放状态。外链自身返回 404 时链接存在也不能恢复文件。相关媒体、公式及可见性专项 47 passed、1 条既有依赖弃用提示；本轮无生产代码变更。真实手机、其他编码和远程站点的跨域、访问限制、弱网及失效资源仍需实测。

### W3 受限正文与通知组合验收（2026-11-29，部分完成）
- L184-AF 核对 CC98 [NotificationController 固定版本](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/NotificationController.tsx)：登录时获取未读消息，使用连接事件接收变更，跨标签页同步计数；本站继续用现有服务端事件、可见性检查与通知页，没有复制上游代码。GitHub CLI 的现有凭据返回 401，上述公开源码通过网页只读核对。
- `tests/test_mention_notifications.py` 新增跨状态用例：待审正文及提及不外发；审核公开后仅公开区提及收到通知；读者待审回复不解锁，审核通过后可见，撤下其公开回复后重锁；将公开提及移入受限区的更正待审时保留原通知，审核通过后旧提及通知隐藏且受限提及不新增通知，通知内容不含秘密。初版测试分别将演示账号邮箱写错、误用审核前楼层版本、误将待审更正当作已生效；按实际账号、版本及审核语义修正后通过。
- `hidden-notification-journey.js` 在新建隔离库 `%TEMP%/community-l184-hidden-notice-v1.sqlite` 和本机 18969，使用真实网页入口发表、审核、查看通知、发表及审核解锁回复、撤楼、更正及审核；Chromium/Firefox 各 1100px/390px 通过，截图 `hidden-notice-{chromium,firefox}-{1100,390}.png`。浏览器宽度模拟不等于手机真机；未验证所有通知类型或跨服务缓存。
- 通知、回复后可见、待审、更正、撤楼及收件箱相关 6 组 `pytest` 为 67 passed、1 条既有依赖弃用提示；追加最终源码权限断言后该新增用例单独复验 1 passed。此轮只增加测试及证据，上一阶段全站 580 passed 的生产代码没有改变，不能将专项数字称作新全站回归。

### W3 编辑器固定样例响应（2026-11-29，部分完成）
- L184-AD 使用独立库 `%TEMP%/community-l184-editor-performance-v1.sqlite`、本机 18970，先后运行 Playwright 的 Chromium 159.0.8154.6 和 Firefox 159.0；每个浏览器分别以 1100px、390px 新建上下文，在无其他草稿副本与有 20 个各约 16,000 字符副本两种情况下测量。脚本 `docs/worklog/l184/editor-draft-performance.js`。每组键盘自动化插入 8 次中文字符，记录 input 事件至两个动画帧的间隔；它不是系统中文输入法测量，也没有覆盖输入 150ms 后的副本列表更新。
- Chromium 在上述四组的输入至两帧范围依次为 3.7–14.0、2.6–14.1、2.7–8.9、4.0–8.3ms；Firefox 依次为 1–8、2–20、2–7、2–7ms。每组只测一次整篇预览，四组依次为 Chromium 53/32/46/43ms、Firefox 102/49/67/54ms，包含自动化和本地请求；不足以推断缓存、负载或真实设备下的性能。
- 固定公式样例为行内分数加根号、块级积分，输入至两个公式出现，每组连续 5 次，包含 450ms 防抖、调度、请求和渲染。四组依次为 Chromium `[532,474,486,485,485]`、`[512,476,475,479,468]`、`[538,493,484,485,484]`、`[528,498,490,488,498]` ms；Firefox `[497,528,494,487,501]`、`[499,516,490,484,490]`、`[473,511,500,480,504]`、`[494,513,487,488,483]` ms。顺序为 1100px 无/有副本、390px 无/有副本，每组使用新上下文但组内缓存逐渐变热；非性能承诺，不能代表纯 KaTeX 耗时。
- 未取得 CC98 同浏览器、网络和缓存条件的数据；先前默认代理下的导航超时见 L184-Z，后续直连与访客登录限制见 L184-AG。未测真实输入法、手机设备、弱网或更大规模草稿，不能将本站样例称为跨站比较。
- L184-AE 补测同一隔离库、两浏览器各两宽度，预置 20 个每个约 16,000 字符的草稿副本，脚本 `editor-interactions-performance.js`。输入事件至副本列表 DOM 更新含 150ms 防抖，Chromium 1100px 六次为 165.1/163.8/165.8/162.8/161.2/161.3ms，390px 为 171.5/164.3/162.4/156.0/156.1/165.2ms；Firefox 依次为 172/170/174/161/167/166ms、159/167/167/162/168/166ms。此间隔包括事件循环调度，不能直接作为列表代码执行时间。
- 同次测试从点击至首张表情图片加载完成：Chromium 两宽度 110/90ms，Firefox 95/90ms；随后往返切组各六次，Chromium 为 `[42,25,33,23,29,26]` / `[67,46,22,22,25,25]` ms，Firefox 为 `[125,52,39,43,43,39]` / `[140,57,39,41,40,42]` ms；点击首个表情至源码出现 ID 依次为 Chromium 35/28ms、Firefox 43/32ms。首次切到另一组的图片比后续缓存热时慢；这里只等待每组首张图片，不代表整个网格下载完成。包含本机服务与自动化操作，样本少且顺序固定，不能当作真实性能承诺或 CC98 对比。

### W3 多标签草稿保护（2026-11-29，部分完成）
- L184-AC 先在同账号、同讨论的两个标签页复现：分别输入后刷新，原本共享的本机记录会让一页恢复另一页的内容。沿用账号、目标及引用楼号的原有分键，并为页面写入单独快照；刷新优先读取该标签页的快照，复制标签页后各自编辑也会分开。原共享记录保留为旧稿兼容和最近稿，关闭的页面可从「其他本机草稿」查找。恢复前确认并保留当前稿，快照写入失败时中止替换；主动删除其他副本有警告，当前标签页删除不自动清除其他副本。
- `draft-multitab-{browser,recovery,boundaries,race}.js`、`draft-corrupt-{pointer,canonical}.js` 在隔离 Chromium/Firefox、1100px/390px 核验独立刷新、复制标签、关闭后找回、取消恢复、存储额度失败、选择后被其他标签改写、主动删除、指向缺失及损坏记录；有效副本可恢复，损坏原始记录保留。首轮竞争测试的按钮名称写错；Firefox 刷新前还会触发失焦保存，因此缺失副本用刷新时故障注入复核。截图 `draft-tabs-{chromium,firefox}-{1100,390}.png`。
- `draft-multitab-attachments-{final,ff-final}.js`、`draft-multitab-submit-{final,ff-final}.js` 和 `pending-upload-{browser-tabs,boundaries-tabs}-{final,ff-final}.js` 在隔离库 `%TEMP%/community-l184-multitab-final-v1.sqlite`、`%TEMP%/community-l184-multitab-ff-final-v1.sqlite` 的 18972/18971 验证待上传与已上传附件不串、恢复前保存原稿、待上传阻止发表、丢失提交回执后按原 intent 重试不重复发表。`draft-migration-browser-tabs-ff-final.js` 复验旧稿迁移和上传中不能切换；`uncertain-draft-browser-tabs.js`、`draft-storage-browser-tabs.js`、`draft-receipt-current-tabs.js` 复验待确认稿、存储故障及账号隔离。原 18974 隔离库因多次重复试验积累暂存文件触及额度，另建上述库后通过；固定正文的提交脚本在旧库重跑也会命中先前发表记录，新库复验通过。
- `draft-multitab-session-files-{final,ff-final}.js` 模拟 sessionStorage 禁用：本次 Chromium 刷新显示乙正文及乙附件，Firefox 显示甲正文及甲附件；两者均提示无法区分标签页，可手动查找其他副本。该样例不保证所有浏览器的原生表单恢复行为。本机副本会占用浏览器存储，需用户核对后清理；无法读写本机存储或脚本未加载时不能保证刷新恢复。没有跨设备同步，也没有真实手机/输入法验收。
- 最终 `node --check site_app/static/editor-draft.js` 通过；全站 `uv run --locked --no-sync pytest -q` 为 580 passed、1 条既有测试客户端依赖弃用提示，388.12 秒。此次主要改动是浏览器脚本，动态行为以本节双浏览器回执为准。

### W3 表格内容完整性补验（2026-11-29，部分完成）
- L184-AB 复现数据行比表头多列时，原 GFM 解析器保留源码却从网页及结构化阅读结果中丢弃多余列。现在调用锁定的 `markdown-it-py` 4.3.0 表格内部 `escapedSplit`/`mdTrim` 与解析器保持同一分隔规则：有多余列时整段回退为普通段落，行内 Markdown 仍会解析；合法转义竖线和代码中的转义竖线不会误判。升级该依赖时必须复核内部接口及这些用例。没有改变正文存储或受限内容的服务端裁切。
- 隔离库 `%TEMP%/community-l184-table-extra-v1.sqlite`，`table-extra-browser.js` 在 Chromium/Firefox 各 1100px/390px 核验预览、发表、转义竖线和访客 HTML/API：多余公开单元格可读，同一行的受限内容不对访客出现。截图 `table-extra-{chromium,firefox}-{1100,390}.png`。`tests/test_reply_visible.py` 另检查系统引用不泄露。
- `table-extra-mini.cjs` 对现有小程序阅读模型和隔离 API 核验公开多余单元格、公式及访客权限；在原 App 代码的独立临时副本中，`table-extra-app-widget-test.dart` 两宽度 2 项通过，依赖锁与原工程哈希一致。均不是微信/App 真机；复查 `adb devices -l` 没有连接设备。旧版合成库的 23 条公开帖对照未变；真实历史数据待验。
- 涉及格式、可见性和读取专项 87 passed；最终 `uv run --locked --no-sync pytest -q` 全站 580 passed、1 条既有测试客户端弃用提示，351.53 秒。隔离服务 18975 和两个本次浏览器已关闭，证据及临时库保留。

### W3 小程序附件兼容续接（2026-11-29，部分完成）
- L184-X 在 `community-mobile/miniprogram/utils/attachments.js` 和 `pages/discussion/detail.js` 扩展原有读取流程：元数据只接受同服务固定附件路径、合法 ID、已知服务端类型和 20 MiB 内正整数大小。PNG/JPEG/WebP/GIF 走图片预览，PDF/DOCX 走文档预览；TEX、文本、代码、ZIP 保留名称并提示到网页版下载。旧格式、未知类型、越界和错误路径仍被过滤。
- 点击时重新核对当前账号、专题、楼层和附件；使用原有 Bearer 权限下载，成功后通过 `FileSystemManager.getFileInfo` 将实际字节数与重新核对的元数据比对，换号/离页或大小不符不打开，并尝试删除未交给预览的临时文件；删除失败时仍由微信管理临时文件。微信公开类型定义记录的接口及 PDF/DOCX 支持参见 [微信小程序 API 类型声明](https://github.com/wechat-miniprogram/api-typings/blob/master/types/wx/lib.wx.api.d.ts)；未复制该第三方代码。
- 自动检查：最终临时文件清理修改后重新运行 `node --test --test-reporter=spec`（`UV_NO_SYNC=1`）411 passed、1 skipped、0 failed；独立逻辑测试覆盖 20 MiB 边界、格式、其他文件回退、下载大小不符、换号、撤楼、重复请求及清理尝试。静态检查 18 WXML、3 WXSS、32 JS、错误 0。开发者工具对同步最终脚本后的 `%TEMP%/community-l184-wechat-snapshot-v1` 独立副本再次返回 `compiled=true`、错误及警告列表空，但状态含 `× Preview`、自动化未连接，不代表原生界面验收。
- `mini-attachment-live.cjs` 对 18981 隔离服务走真实上传、发表和下载：访客拿不到受限附件的元数据且直达 404，作者下载恰好 20 MiB 合成 PDF 及 12,971,095 B 真实论文 DOCX 后与原字节一致；最终修改后重启隔离服务再次通过。微信文件信息与原生查看器由测试替身模拟。真实 DOCX 来源、固定版本和许可见 `docs/real-document-preview-assessment.md`。
- 微信 IDE 对临时副本的关闭命令超时；截至检查 127.0.0.1:38770 仍由 PID 9644 监听、临时项目文件监视 PID 16208 存在，已在车道表登记并避免强杀。微信真实设备、合法 HTTPS 下载域名、原生预览和 TEX/ZIP 在小程序内下载尚未完成；L169 App 仍未改动。

### W3 Flutter 组件混排与附件隔离联验（2026-11-29，部分完成）
- L184-D 只读复制 `community-mobile/app` 的 `lib`、`assets`、`pubspec.yaml` 和锁文件到 `%TEMP%/community-l184-flutter-snapshot-v1`，使用 Flutter 3.50.1 离线解析锁定依赖；复制前后 9 个 `lib` 文件及两个依赖文件的 SHA-256 相同。L169 已暂停，原 App 工作区及设备没有修改。`adb devices` 显示当前无连接设备，组件测试不代表 Android 或 iOS 真机。
- 在独立 `%TEMP%/community-l184-app-compat-v1.sqlite` 和 18981 服务中，用 `capture-app-fixtures.py` 请求网站实际 API，取访客、已有待审回复、作者和公开回复解锁后的同一混排楼层投影；令现有 Flutter `DiscussionPage` 渲染这些响应。`app-mixed-widget-test.dart` 覆盖四种身份及 390/1100 宽度，8 项通过：受限内容不提前出现，作者和公开回复者可见；中文、行内和块级公式、金额、代码、表情替代文字可读，GitHub、外链图及 B 站第 2 P 提供复制链接。
- 发现跨端缺口：`capture-app-attachments.py` 经同一真实 API 暂存并发表 40,201 B PNG、2,097,169 B 合成 PDF 和 TEX。API 返回三份附件；`app-attachment-widget-test.dart` 的 1 项测试确认现有 Flutter 界面只显示 PNG，另两份不显示。当前 `attachments.dart` 对 PNG/PDF 限制 2 MiB，`community_api.dart` 对下载也有相同上限；此验证记录现状而非兼容成功，须在 App 车道允许续接后扩展受控下载及其设备测试。合成 PDF 仅作大小/类型边界测试，不作为真实文档预览样例。
- 检查没有修改 L169 文件；此卡只保留捕获及组件测试脚本，真实设备、所有扩展附件、App 内播放和 iOS 仍待验。用户明确要求暂停 L169，不能据该回执称跨端附件完成或部署。

### W3 历史正文与公式补验（2026-11-29，部分完成）
- L184-O 使用附件升级审计先前由冻结旧版 `community-local-baseline@7db30a2c` 创建的合成库 `%TEMP%/community-l184-attachment-audit-veasiuj4/old.sqlite`；两个审计脚本都只读旧库和旧检出。`old-content-audit.py` 比较旧、新解析后的文字、代码、链接与公式序列，23 条公开合成旧正文均一致；这不保证任意历史 Markdown 内容的格式与旧版完全一样。
- `old-content-upgrade.py` 将旧库备份到独立新目录后升级，23 条可公开楼层的 `sourceMarkdown` 保留，API 的 `blocks` 与逐条预览接口一致；SQLite 完整性及外键检查通过。此次升级库在 `%TEMP%/community-l184-old-content-88lzvh7o/upgraded.sqlite`。
- 本机 Chromium/Firefox 各 1100px/390px、有/无 JS 打开典型历史第 3 楼：金额和代码原样、问题与 PDF 附件链接保留；有 JS 时两个有效公式渲染、错误公式提示并保留源码，无 JS 时三个公式均保留源码，页面无横向溢出。脚本 `old-content-browser.js`，截图 `old-content-{chromium,firefox}-{1100,390}-{js,nojs}.png`。
- 仅为旧版合成样本；真实历史库和移动真机未验。旧版直接回退仍会泄露受限附件，不能把本次升级检查视作安全回退或部署许可。

### W3 小程序读取模型混排联验（2026-11-29，部分完成）
- 范围：L184-M，只新增隔离夹具与联验脚本，不修改小程序、App 或其他车道代码。`make-mobile-compat.py` 建立独占新库 `%TEMP%/community-l184-mobile-compat-v1.sqlite`，在 102 主题放置中文、粗体、颜色、行内/块级公式、金额、代码、静态表情、GitHub、外链图片、B 站第 2 P 与回复后可见内容；为测试账号设已验证邮箱并放一条待审回复。服务运行在 18981。
- `node docs/worklog/l184/mobile-mixed-compat.cjs` 以真实 HTTP 读取网站 API，再调用小程序现有 `utils/read_model.js`：访客和待审者收不到受限正文，作者可见，待审者用 API 正式发表公开回复后解锁；小程序模型可得到中文、公式节点、金额与代码文本、表情替代文字，以及 GitHub、图片和 B 站第 2 P 链接。图片和视频在该模型中是链接回退，本次不声称小程序直接显示图片或播放视频。
- 首次脚本将行内代码误当独立代码块，已按模型真实语义修正；再发现样例用户未验证邮箱，故仅在隔离夹具标记已验证后完成公开回复。随后以 `make-mobile-compat.py` 指定全新临时路径重建 `community-l184-mobile-compat-v2.sqlite`、重启隔离服务并完整重跑通过；脚本拒绝覆盖已有数据库。该测试不是微信运行时、实际设备或 App 验收；不代表未测的附件下载和受限附件跨端已通过。

### W3 GIF 扩展兼容补验（2026-11-29，部分完成）
- 范围：L184-G，仅添加 `docs/worklog/l184/gif-fixture-server.py` 和 `gif-compat-browser.js`；未修改生产表情清单或首发的 18 张静态素材。用现有原创圆规猫 PNG 生成仅供隔离测试的 192×192、两帧 GIF；测试服务只允许打开指定临时库，并临时注册 `fixture-gif`。浏览器拦截清单和测试图片请求以构造未来分组，模拟真实接入时的清单与文件，不能视为已发布 GIF 表情包。
- Chromium/Firefox 各 1100px、390px：首次打开原组时未请求 GIF，选择测试组后才请求；通过不同时刻的元素截图比较观察帧变化，插入光标位置、撤销重做、整篇预览、发表后图片路径及 API 的原始 ID 和替代文字均通过。隔离库 `%TEMP%/community-l184-gif-v1.sqlite`、服务 18982，图片 `%TEMP%/community-l184-fixture.gif`，截图 `gif-panel-{chromium,firefox}-{1100,390}.png`。首轮测试脚本因隔离执行环境没有 `process`、后因 canvas 无法代表动画当前帧而误报；改为测试专用图片服务和多次元素截图后通过。
- 未验证微信和 App 真机的 GIF 动画、网络条件及性能；首次要求的母版和早期截图依旧不在当前会话，首发为本次新生成的替代原创素材，详见 `docs/emoji-assets.md`。

### W5-09 全站状态第一阶段（2026-11-29，部分完成）
- 范围：L184-S 的网页错误页、讨论列表和专题失败重试；未改 L182/L183。参考 `CC98-PWA@48a97c01/src/hooks/useInfList.ts` 第 31–59 行及 `src/components/LoadingCircle/index.tsx`：区分加载中、结束和失败；本站沿用服务端页面与现有增量列表，没有复制上游代码。
- 原有通用错误页把 503、无权限和参数错误都称作“这篇内容现在不能看”，且搜索框因共享 `message` 自动抢焦点。现在分别提示服务不可用、内容不可用、需要登录或操作未完成，保留具体原因；401 给登录入口，错误页不自动聚焦搜索框。服务故障仅在 GET 时提供原地址重试，POST 不提供重发入口；讨论列表及专题查询故障提供重试。无效网页 GET 地址显示中文状态和首页入口，API 和非 GET 的框架参数错误仍保持原 JSON 行为。
- 测试：错误页、阅读、登录、楼层和 CSRF 专项 76 passed；补充列表与搜索专项 43 passed；增加异常地址后阅读/网页专项 49 passed。最初一次专项命令误写两个测试文件名而未执行，改用实际文件名后重跑通过。全站 550 项结果是这些状态修改前的基线，最新全站另行记录。
- 浏览器：隔离 `%TEMP%/community-l184-error-v1.sqlite`、18983，本机 Chromium/Firefox 各 1100px/390px、无 JS 且开启减少动画设置，验证服务故障的键盘重试保留原楼号、列表和专题失败后恢复、404、无效 URL、未登录 POST 与登录入口；脚本 `docs/worklog/l184/error-states-browser.js`，截图 `error-{chromium,firefox}-{1100,390}.png`。首次自动脚本过早读取导航导致误报，增加导航等待后两浏览器通过。可访问性只核对语义与键盘，未实际使用屏幕阅读器或真实手机。
- 在独立 45 主题库 `%TEMP%/community-l184-list-state-v1.sqlite`、18990 补验增量列表：Chromium/Firefox 的两种宽度均通过加载中 `aria-busy` 与状态文本、500 后保留结果并重试、600ms 模拟慢响应期间重复点击与更改搜索、空页后继续和 409 后重新查询。脚本 `list-state-browser.js`、截图 `list-state-{chromium,firefox}-{1100,390}.png`；这是受控请求延迟，不是真实移动网络测试。
- 遗留：全站其余空态、加载与慢网、实际屏幕阅读器和真实设备仍待核验；W5-01 真实邮件前置未完成。未部署。

### W5-09/W5-05 最近阅读失败恢复（2026-11-29，部分完成）
- 车道 L184-AL：针对个人中心网络错误后只提示重试但没有操作入口的问题，在 `templates/account.html` 与 `static/recent-reading.js` 增加“重试最近阅读”。点击后先把键盘焦点放到状态提示，再重新请求；仍先清除旧链接，并由服务端重新核验账号、主题及楼层可见性。登录失效不提供误导性的重试，保留清空记录。
- CC98 参考：`CC98-PWA@48a97c015072d5a257e3f9c2d5dcc7a7e4e31522/src/hooks/useInfList.ts` 的加载和失败状态、`src/models/history.ts` 的阅读历史管理；本站依现有服务端核验和会话存储实现，没有复制上游代码。
- 验收数据：全新隔离库 `%TEMP%/community-l184-recent-retry-v1.sqlite`，服务 `127.0.0.1:18972`，合成用户 qiao-bei 和讨论 102。先运行浏览器测试时因按钮不存在而超时，补齐后通过。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_recent_reading.py tests/test_account_navigation.py tests/test_public_profile_web.py`：17 passed、1 项既有依赖弃用警告；`node --check site_app/static/recent-reading.js` 通过。这不是完整全站测试，工作区仍含暂停中的 L184-AJ 修改。
- 浏览器：Chromium、Firefox 各 1100px 和 390px 检查模拟网络失败、Enter 重试和焦点、已恢复记录、失效登录不显示旧链接，以及 700ms 延迟中清空记录后旧请求不能恢复；390px 无 JS 页面保留说明和账号导航。`docs/worklog/l184/recent-retry-browser.js` 及 `recent-retry-{chromium,firefox}-{1100,390}.png` 为脚本和截图；延迟为模拟，不是真实网络或手机。
- 遗留：W5-09 的其余全站状态、屏幕阅读器及真实设备仍待验；未部署。详情及独立服务关闭情况见车道。

### W5-07/W5-09 通知筛选空态（2026-11-29，部分完成）
- 车道 L184-AM：`templates/notifications.html` 区分全部通知为空、分类无结果及未读筛选无结果；筛选参数或游标出错时只显示错误，不再同时误称没有通知。未改通知 API、数据、过滤或权限。
- 参考 `Forum@d25e2e41/Components/NotificationController.tsx` 的登录、未读计数与跨窗口同步；`CC98-PWA@48a97c01/src/hooks/useInfList.ts` 的列表加载状态。两份仅作为交互参考，本站空态按现有筛选语义实现，未复制上游代码。
- 自动检查：先新增 `test_empty_states_distinguish_filters_from_query_errors`，旧实现失败；最终 `uv run --locked --no-sync pytest -q tests/test_notification_inbox.py tests/test_publication_notifications.py tests/test_pending_reply_review.py tests/test_account_navigation.py` 为 36 passed、1 项既有依赖弃用警告，覆盖空分类、未读、非法条件、跨用户游标及已有权限行为。
- 浏览器：全新隔离库 `%TEMP%/community-l184-notice-empty-v1.sqlite`、合成用户 lin-an、合成已读系统通知、本机 18972；Chromium/Firefox 各 1100px/390px 无 JS 验证键盘切换类别、只看未读和显示全部、分类空态及无效筛选 422。脚本 `docs/worklog/l184/notice-empty-browser.js`、截图 `notice-empty-{chromium,firefox}-{1100,390}.png`。首次夹具经 PowerShell 管道写入的中文正文变成问号，导致脚本等待失败；修正为 ASCII 合成正文后两浏览器通过，不影响产品中文空态。
- 遗留：设备、屏幕阅读器和完整站点状态仍待验；未部署。工作区保留暂停中的编辑器改动，36 项专项不代表全站回归。

### W4-04/W4-06 收藏页跨标签会话（2026-11-29，部分完成）
- 车道 L184-AN：隔离浏览器复现林安打开收藏及私人分组后，在同浏览器另一标签退出并换为乔北，旧页仍显示林安的分组和页头身份。参考 `Forum@d25e2e41/Components/UserCenter/MyFavortitesManage.tsx` 的分组管理、成功/失败状态与 `MyFavoritesPosts.tsx` 的列表加载；上游源码不能证明本站的换号策略，本站按账号私有与既有 CSRF 合同自行处理。
- 修改 `templates/bookmarks.html`、新增 `static/bookmark-session.js`：启用 JS 时，初载、跨标签事件、重新聚焦和浏览器返回先隐藏旧页，并通过现有通知摘要接口核对当前账号；失效或账号变化提示重新打开，失败或 10 秒超时可重试，未提交的分组名称留在页面。每次检查递增序号并取消旧请求，迟到的旧响应不能重显上一账号。服务端原有权限、私有缓存和游标规则不变。L184-AO 随后将此脚本更名并复用于关注和通知页，见下方回执。
- 验收：原 v1 隔离库的 Chromium 先真实复现旧分组可见；重建全新 `%TEMP%/community-l184-bookmark-switch-v2.sqlite`、本机 18972 后，Chromium/Firefox 的 1100px/390px 从网页创建分组并换号，确认旧分组和旧页头隐藏、重新打开为新账号；模拟失败后键盘重试保留未提交组名、模拟旧响应与换号乱序不重显，结束后从网页删除本轮测试分组。390px 无 JS 的正常收藏入口仍可用。脚本 `bookmark-switch-browser.js`，截图 `bookmark-switch-{chromium,firefox}-{1100,390}.png`；`bookmark-switch-timeout.js` 实测双浏览器 390px 约 10066/10063ms 超时并重试成功，延迟为人工模拟。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_bookmarks_list.py tests/test_following_feed.py tests/test_account_navigation.py tests/test_notification_inbox.py`：14 passed、1 项既有依赖弃用警告；`node --check site_app/static/bookmark-session.js` 通过。
- 边界：自动隐藏依赖脚本、跨标签事件或再次聚焦；无 JS/脚本加载失败时旧页面需手动刷新，已发送给浏览器的 DOM 不可撤回。此保护目前只覆盖收藏管理页，其他本人页面未按本卡验证；真机与实际屏幕阅读器待验。隔离浏览器不是独立用户设备；未部署。

### W4-05/W5-07 私人列表跨标签会话（2026-11-29，部分完成）
- 车道 L184-AO：在新隔离库 `%TEMP%/community-l184-private-list-v1.sqlite` 用林安的合成关注和私有通知，通过网页在另一标签退出/登录乔北后，确认原关注动态、通知及旧页头身份仍可见。参考 `Forum@d25e2e41/Components/UserCenter/MyFavoritesPosts.tsx` 的筛选和加载、`Components/NotificationController.tsx` 的跨标签通知同步；上游不能证明本站隐私处理策略。
- 将 L184-AN 的 `bookmark-session.js` 改名为 `private-page-session.js`，提取 `_private_session_head.html` 和 `_private_session_status.html`，用于 `bookmarks.html`、`following.html` 和 `notifications.html`。保留既有 API、服务端权限和筛选语义；校验暂不可用时隐藏内容并可重试，成功保留原筛选；会话变化后链接重新打开当前账号页面。其他本人页面仍未覆盖。
- Chromium/Firefox 各 1100px/390px 用真实网页登录，在另一标签直接登录乔北（不先退出）后验证旧关注、通知和身份隐藏；故障重试、焦点及筛选保留，重新打开通知不显示林安私有消息。390px 无 JS 的正常关注与通知浏览可用。脚本 `private-list-switch-{diagnostic,browser,history}.js`，截图 `private-list-switch-{following,notifications}-{chromium,firefox}-{1100,390}.png`；换号后浏览器后退也未显示旧通知和身份。可在指定的全新隔离演示库启动后运行 `uv run --locked --no-sync python docs/worklog/l184/private-list-switch-seed.py` 重建样本；脚本只接受同名临时库且不会创建数据库。共享组件变更后再次运行 `bookmark-switch-browser.js` 双浏览器通过，Chromium 390px 超时重试再次通过。
- `uv run --locked --no-sync pytest -q tests/test_bookmarks_list.py tests/test_following_feed.py tests/test_account_navigation.py tests/test_notification_inbox.py tests/test_publication_notifications.py`：32 passed、1 项既有依赖弃用提示；`node --check site_app/static/private-page-session.js` 通过。全站回归另记。
- 当前工作区全量 `uv run --locked --no-sync pytest -q`：599 passed、1 项既有测试客户端依赖弃用警告，327.01 秒；包含已暂停且尚未跨端验收的 L184-AJ 改动，不代表编辑器或部署验收完成。
- 边界：自动隐藏依赖脚本与账号变化事件/聚焦；无 JS 或脚本失败需手动刷新，已送达浏览器的 DOM 无法撤回。真实设备、屏幕阅读器和未覆盖的私人页面仍待验；未部署。

### W5-02/W6-07 本人治理记录换号保护（2026-11-29，部分完成）
- 车道 L184-AP：用隔离账号和合成私人记录复现举报列表、举报回执和“我的处理记录”在另一标签直接换号后仍显示旧信息。参考 `Forum@d25e2e41/Components/UserCenter/Navigation.tsx` 本人入口及 `Components/Topic/Topic-ManageHistory.tsx` 管理记录；上游源码不能证明本站账号切换规则。
- 将已有 `_private_session_head.html` / `_private_session_status.html` 和 `private-page-session.js` 接入 `templates/reports.html`、`report_receipt.html`、`my_content_moderation.html`。会话变化后回执页的恢复入口返回当前账号的举报列表；服务端所有权、CSRF、原路由和接口无改动。核对失败先隐藏旧页，成功重试保留当前页面。
- 隔离库 `%TEMP%/community-l184-private-records-v1.sqlite`、本机 18972：`private-records-diagnostic.js` 在 Chromium 390px 复现三处旧记录可见；`private-records-browser.js` 在 Chromium/Firefox 的 1100px/390px 验证直接换号隐藏旧页和身份、键盘重新打开、网络失败重试与焦点；新账号直接请求旧回执返回 404，私人处理理由不出现在其 API。390px 无 JS 可正常查看本人的举报和处理记录。截图 `private-records-{chromium,firefox}-{1100,390}-*.png`；合成库运行后可用 `uv run --locked --no-sync python docs/worklog/l184/private-records-seed.py` 重建样本，脚本只写指定临时库。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_html_flow.py tests/test_moderation_withdrawal.py tests/test_account_navigation.py tests/test_notification_inbox.py`：45 passed、1 项既有依赖弃用警告。上次全站 599 passed 早于本卡模板修改；无 JS、脚本失败、已送达 DOM、其他私人页面及真机/屏幕阅读器的限制同 L184-AO。未部署。

### W5-02 本人更正记录换号保护（2026-11-29，部分完成）
- 车道 L184-AQ：隔离账号的待审更正记录中含原文和理由；`private-corrections-diagnostic.js` 在 Chromium 390px 复现另一标签直接换号后，旧标签仍显示两者。参考 `Forum@d25e2e41/Components/UserCenter/Navigation.tsx` 与 `Components/Topic/Topic-ManageHistory.tsx` 的本人入口和处理记录；本站账号保护按现有权限合同实现。
- 只修改只读 `templates/my_corrections.html`，复用已有账号核对片段；没有修改更正提交、编辑器或 L169 App。失败时隐藏记录并可重试，换号后需重新打开当前账号记录；服务端的本人接口权限保持不变。
- `%TEMP%/community-l184-private-corrections-v1.sqlite`、本机 18972：`private-corrections-browser.js` 在 Chromium/Firefox 各 1100px/390px 验证网络错误、重试与键盘焦点、直接换号隐藏正文及理由、新账号 API 不含旧记录；390px 无 JS 可读取本人记录。截图 `private-corrections-{chromium,firefox}-{1100,390}.png`；隔离演示库初始化后可用 `uv run --locked --no-sync python docs/worklog/l184/private-corrections-seed.py` 重建样本。
- `uv run --locked --no-sync pytest -q tests/test_post_corrections.py tests/test_account_navigation.py tests/test_html_flow.py`：36 passed、1 条既有依赖弃用警告。全站 599 passed 早于 AP/AQ 模板更改。无 JS 或脚本失败时须手动刷新，已送达浏览器的 DOM 无法撤回；风评申诉表单含未提交输入，不在本卡覆盖，真实设备及屏幕阅读器待验；未部署。

### W3-03/04 直接输入网页链接及跨端读取（2026-11-29，部分完成）
- 车道 L184-AJ/AK：在 `site_app/textutil.py` 复用 Markdown 解析器的链接识别，并在 `static/site.css` 处理发表页长网址换行；`miniprogram/utils/read_model.js` 去除裸网址的重复显示，同时保留有描述的链接及复制动作。链接识别使用 `linkify-it-py` 2.2.0，完整 MIT 许可和来源见 `docs/third-party/linkify-it-py.md`。不修改暂停中的 L169 App 工程。
- 按 CC98 `Forum@d25e2e41/Components/UbbEditor/buttonConfig.json` 核对链接插入入口；本站使用既有 Markdown 与正文解析，直接输入的显式 HTTP(S) 地址也会识别。代码、公式和不安全链接不自动转链，中文标点不吞入网址；正文源码不变。每个解析段落超过 256 个 HTTP(S) 候选时跳过该段自动识别、保留完整原文，界限与中文标点规则见 `docs/editor-syntax.md`。
- 自动检查：网页链接、回复可见及提及通知 `uv run --locked --no-sync pytest -q tests/test_editor_autolinks.py tests/test_reply_visible.py tests/test_mention_notifications.py` 为 41 passed、1 项既有依赖弃用警告；小程序 `node --test` 为 412 passed、1 项按配置跳过。首轮小程序专项因相同网址重复显示而失败，修复后 4 项通过。此前 599 项网页全量包含 L184-AJ 代码，但早于 AP/AQ 只读模板修改。
- 浏览器：隔离库 `%TEMP%/community-l184-autolink-resume-v1.sqlite` 由前次合成库通过 SQLite 备份创建，本机 18963；Chromium 158.0.8127.37、Firefox 159.0 各 1100px/390px 的 `autolink-browser.js` 验证输入、预览、发表、原始源码、长链接换行、代码和访客不可见；`table-autolink-browser.js` 复验表格插入、撤销、预览发表、窄屏滚动和受限内容。脚本为合成填入，不等同系统剪贴板、中文输入法或真机。截图 `autolink-{chromium,firefox}-{1100,390}.png`。
- 跨端和历史：`autolink-mini-compat.cjs` 读取访客实际 API 并经小程序读取模型核对裸网址只出现一次、HTTPS 复制入口及受限内容不出现；冻结旧版 `community-local-baseline@7db30a2` 的 23 条公开合成帖解析对照未变，真实历史库未验。App 原工程只读复制到 `%TEMP%/community-l184-autolink-flutter-v1`，锁文件和 `read_path.dart` 哈希与原工程一致；Flutter 3.50.1 两宽度组件测试 2 项验证可复制链接、公式和访客不可见，同时发现现有 App 会将同一裸网址显示两遍。首次测试因测试环境直接等待剪贴板而停滞，终止本次独立测试后改为模拟平台剪贴板通过；不代表 App 真机已验或问题已修复。
- `autolink-performance.py` 本机单次样本中 48,000 个字符的重复无效协议片段约 53ms、49,020 字符长网址约 73ms；仅作异常输入防护检查，不是 CC98 同条件性能对照。App 重复显示、真实历史库、真机和 CC98 登录态性能对照仍待处理；未部署。

### W1-07 长帖验收（2026-11-29，部分完成）
- 范围：L184-L 的隔离夹具、查询审计和浏览器回执；未改问题库与新闻车道。依赖 W1-03/05 的新闻回链仍需 L182 联验，故不标全部完成。参考 CC98 `Forum@d25e2e41` 的 `Components/Topic/Topic.tsx`、`Topic-Reply.tsx` 和 `Components/Pager.tsx`：逐页读回复、首尾翻页和跳转；本站保留原有全量旧链接，新链接以稳定楼号分段。
- 数据：`make-long-thread.py` 新建 `%TEMP%/community-l184-thread-{100,1000}-final-v1.sqlite`，两个作者，公开 98/998 楼，11、57 楼撤下，末尾各有待审楼，第 50 楼含回复后可见正文。无 JavaScript 的 Chromium 和 Firefox 在 1100px/390px 均核对第 70 楼新旧链接、撤下提示、旧 API、受限正文不对访客出现；实际点击原楼 → 问题 Q-A → 来源 source-02 → 问题 → 原楼，回到的分段页含目标楼且仅 20 楼。脚本 `docs/worklog/l184/long-thread-acceptance.js`，截图 `long-thread-{chromium,firefox}-{100,1000}-{1100,390}.png`。
- 本机对比：相同页面、浏览器上下文和合成库，JS 关闭，每种情况连续 5 次导航，同一上下文中首请求后缓存逐步变热；同时全站测试及另一浏览器仍在运行，故数值仅为本机有竞争负载的观察，不是设备或网络性能承诺。100 楼分段 HTML 25,465 B、旧页 90,662 B；1,000 楼分段 25,469 B、旧页 883,570 B。Chromium 1100px 的五次加载中位数分别为 29.2/49.3 ms 和 27.2/316.3 ms；390px 分别为 27.4/51.6 ms 和 29.9/327.3 ms。Firefox 相同顺序分别为 33/51 ms、33/263 ms，390px 为 42/51 ms、44/251 ms。这里旧页/窗口都运行当前代码，与 W0 旧版本单次基线不同，不应直接归因于某一次修改；CC98 在线对照仍未完成。
- `long-thread-query-audit.py` 只读打开两份库，访客目标 50/70 楼分别测试限制 1、20、50，连续各 20 次；合成样本中每次 9 条 SQL，其中附件元数据 1 条且只投影长度，不取附件字节。1,000 楼目标 70 的中位数依次为 0.905/1.420/2.191 ms（与回归并行时测量），不能推及含大量引用、附件或生产数据的所有情况。原楼与权限专项此前已验；真实手机、新闻回链和负载代表性仍待后续，未部署。

### 本阶段总回归（2026-11-29）
- 状态页及异常地址修改后 `uv run --locked --no-sync pytest -q`：555 passed，1 条既有测试客户端依赖弃用提示，耗时 329.30 秒。GIF 样例只运行在另一个隔离测试服务，不修改产品代码或此回归数据。
- 最近阅读与外观阶段后 `uv run --locked --no-sync pytest -q`：550 passed，1 条既有测试客户端依赖弃用提示，耗时 324.46 秒；后续改动另列专项验证。
- 附件升级保护及 W1-05 后 `uv run --locked --no-sync pytest -q`：542 passed，1 条现有测试客户端依赖弃用提示，耗时 314.44 秒。
- 完成 W5-02/03/04 当前阶段后 `uv run --locked --no-sync pytest -q`：538 passed，1 条既有测试客户端依赖弃用提示，耗时 309.76 秒；此基线早于随后 W1-05 的变更。
- W5-07/08 后重新运行 `uv run --locked --no-sync pytest -q`：526 passed，1 项测试客户端依赖弃用提示，耗时 305.47 秒。`node --test tests/test_emoji_compat.cjs` 1 passed，小程序通知及弱网模拟 23 passed；小程序隔离 HTTP 联验另为 1 passed。这些结果均不是设备实测。
- `uv run --locked --no-sync pytest -q`：515 passed，1 项现有 FastAPI 测试客户端弃用提示；全站收集后新增的受限表情及审核保护另行专项复验 39 passed。`node --test tests/test_emoji_compat.cjs`：1 passed，为现有小程序读取模型的模拟检查，非真机。
- 前一轮全站为 513 passed、1 failed：新增“我的回复”列表显示了本人已撤下楼层的历史正文，触发既有隐私断言。已改为仅显示撤下状态，相关隐私和待审专项复验后重跑全站通过；没有放宽原有断言。

### 追加权限回归
- 2026-11-28：过期搜索索引不再让已隐藏主题产生额外游标；收藏分组删除后旧分页可恢复；异常超长游标返回 409。`pytest tests/test_search_web.py tests/test_bookmarks_list.py tests/test_following_feed.py tests/test_read_path.py tests/test_reply_visible.py tests/test_auth_form_web.py tests/test_discussion_window.py -q`，81 passed。所有数据均为隔离夹具。
- 2026-11-28：Firefox 159（Playwright 1578）在 1100px/390px、有无 JS 下补验旧 700 楼、新窗口、登录、专题关注、收藏及取消；四组均通过。脚本 `docs/worklog/l184/firefox-cross-browser.js`，截图 `firefox-{1100,390}-{js,nojs}.png`；Chromium 回执保留。
- 2026-11-28：上述变更后的全站 `.venv/Scripts/python.exe -m pytest -q`，420 passed、1 项 FastAPI 测试客户端依赖弃用提示；未运行真实 SMTP、未部署。

### 本轮交接
- 本轮仅用 L184 独立数据库和浏览器会话；验收完已关闭本轮启动的本机服务及 `l184read`、`l184firefox` 浏览器会话，未关闭其他车道的服务。
- 继续工作前先核对 `SESSION_LANES.md` 和 L178/L182/L183；不要重置或覆盖暂停中的 L178 附件与编辑器改动。当前工作区含尚未完成的附件迁移，不能据现有回执部署。
- W1-03 的回复发表回跳已完成，新闻车道回链仍待 L182；W5-01 尚缺真实 SMTP 及非演示注册 API 策略。W5-06 的普通待审回复已可审核通过并事务内通知，退回修改/拒绝未完成；W5-07/08 的当前范围及未完成事项见上方回执。W3 已续接，完成范围和未决事项见上述逐卡记录及 `docs/editor-gap-matrix.md`。
- 关注、收藏与动态接口见 `docs/following-bookmarks.md`；未直接复用 CC98 源码或第三方表情。MathLive 的版本、来源、完整性与许可证见 `site_app/static/vendor/mathlive/README-community.md`。
- 2026-11-29 本轮复核后，已关闭本会话启动的 18994、18995、18996 测试服务及 `l184editorflow` 浏览器；隔离数据和验收证据保留，未操作其他车道进程。
- 2026-11-29 续接阶段：全站 555 passed；完成 W1-07 长帖、W5-09 错误状态、W3 GIF、历史正文及小程序只读模型的上述阶段验证。已关闭本会话使用的 18980–18985、18990、18998 服务及 `l184recent`、`l184recentfirefox`、`l184old`、`l184oldfirefox` 浏览器，临时库和截图保留。W5-09 及 W3 仍为部分完成；回退旧代码会暴露受限附件，禁止直接回退或据当前回执部署。
- 2026-11-29 L184-U 续接：本轮隔离服务 18978 和 `l184upload`、`l184uploadfirefox` 浏览器已关闭；测试库和脚本保留。微信独立编译副本仍有监听及监视进程，已在 `SESSION_LANES.md` 登记，未强制结束。
- 2026-11-29 L184-V 续接：隔离服务 18978 和 `l184storage`、`l184storagefirefox`、`l184script`、`l184scriptfirefox` 浏览器已关闭；合成数据库和浏览器脚本保留。

### W3-03/04 正文内楼层引用（L184-AR，2026-11-29）
- 状态与范围：本卡阶段完成；W3 编辑器整体验收仍未完成。复用 W3 的源码、预览、楼层与回复可见性流程，不改旧的 `quoteRef`，不改暂停的 L169 App。
- 前置证据：W3-02 已有引用回复与原楼权限，W3-03/04 已有 Markdown 预览、源码草稿及 KaTeX；原来的引用回复只能在正文前显示单处，不能在正文里混排多个楼层。
- CC98 参考：`Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 第 20–29、72–76、111–129 行的源码状态、选区和插入流程，以及 `Components/Topic/Topic-Reply.tsx` 的楼层交互；按本站权限模型实现，未复制上游代码。
- 本站变更：`textutil.py` 解析 `:floor[主题号:楼号:版本]:`，`inline_quotes.py` 及预览、阅读 API 根据当前读者核对公开原楼、可见性和版本；原楼更正提示查看原楼，撤下或非公开时只提示不可用，同一正文前 32 项解析，其余保留源码并提示。标记本身不保存昵称或摘录；重复引用复用本次请求内的权限判断和摘录。编辑器新增「引用楼层」，核对同站链接和版本后在选区光标端插入，可撤销重做；异步核对期间正文或选区变化会拒绝旧插入。普通网址中的同形文本保持网址，引用插在网址末尾时自动加入间隔。语法和旧客户端限制见 `docs/editor-syntax.md`。
- 验收数据：`%TEMP%/community-l184-inline-quote-v1.sqlite` 独立合成库，127.0.0.1:18962；主题 102 的第 2 楼为公开内容、第 3 楼为乔北的受限内容；访客、未回复者、待审回复者、公开回复者、作者及站务由专项测试覆盖。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_inline_quotes.py tests/test_quote_permissions.py tests/test_reply_visible.py tests/test_editor_formatting.py tests/test_editor_tables.py tests/test_editor_autolinks.py tests/test_mention_notifications.py` 83 passed；后来 URL 边界及权限缓存改动后 `tests/test_inline_quotes.py tests/test_reply_visible.py tests/test_editor_autolinks.py` 45 passed，新加缓存和受限区嵌套后 `tests/test_inline_quotes.py` 12 passed；均有 1 条既有测试客户端依赖弃用提示。`node --check site_app/static/editor-inline-quote.js` 通过。最初专项命令写错了一个不存在的测试文件名，未执行测试；另一次全站在权限缓存修改后主动中止，最终全站结果另记。
- 实际走查：本机 Headless Chromium 158、Firefox 159，各 1100×844 和 390×844，验证中文文本选区保留、两处引用、无效及外站链接、撤销重做、刷新恢复、公式和整篇预览、发表以及访客正文和 API 的受限内容；两浏览器 390px 另验证模拟 800ms 请求中继续编辑、网址尾插入和三个编辑入口。脚本 `docs/worklog/l184/inline-quote-{browser,race-browser}.js`，截图 `inline-quote-{chromium,firefox}-{1100,390}.png`。一次并行脚本过早读取 Firefox 发表后的导航地址，随后增加导航等待；顺序复测通过。
- 兼容与权限：旧 `quoteRef` 不变；旧阅读模型只需识别既有 text/link 类型。小程序现有读取模型接隔离 API 检查到引用文字和打开原楼入口，且未收到受限摘录；`docs/worklog/l184/inline-quote-client.cjs`。这不是微信真机测试；App 隔离组件后续补验见 L184-AS。无 JS 时按钮隐藏，可继续手写标记。原楼引用不保存历史摘录，故原楼内容变化后只提示变化。
- 历史正文：只读 `%TEMP%/community-l184-attachment-audit-veasiuj4/old.sqlite`，`uv run --locked --no-sync python docs/worklog/l184/inline-quote-history.py` 对比启用和关闭新标记时的投影；23 条公开合成旧楼均未改变。真实旧帖若在普通正文恰好包含该新标记，可能被解析成引用；真实历史库仍需验证。
- 遗留与下一卡：真实手机、真实历史库、App 原生导航、实际中文输入法、CC98 登录态同条件性能对照和其他 W3 验收仍待完成；回退旧版会暴露受限数据的问题未解决，未部署。本卡服务 18962 及本会话 Chromium/Firefox 已关闭，隔离库、脚本和截图保留。

### W3 正文楼层引用跨端只读补验（L184-AS，2026-11-29）
- 工作车道与范围：只读复制暂停中的 `community-mobile/app` 的 `lib`、`assets` 和依赖文件到 `%TEMP%/community-l184-inline-quote-flutter-v1`，不更改原 App 工程。L184-AR 已验证实际 API、访客与作者权限及网页；本卡仅补隔离组件阅读。
- 合成数据：重启 18962 的 L184-AR 测试服务，以 `inline-quote-capture.py` 从第 12 楼的真实 API 捕获访客和引用原楼作者的投影；访客响应没有受限摘录，作者响应有。原始 `read_path.dart` 与副本复制时 SHA-256 均为 `93d7c9d0714b09692511ea271f68010e2669a3e8e5c52c37f4c96ff4262e562b`；原锁文件与初始副本哈希一致。离线 `flutter pub get --offline` 将副本锁文件中的包源由 `pub.flutter-io.cn` 改为 `pub.dev`，对比确认其余版本和哈希不变，原锁文件未更改。
- 组件测试：Flutter 3.50.1，`flutter test --no-pub test/inline_quote_test.dart --reporter expanded`，访客和作者各 390/1100 宽度共 4 passed；文字包含第 2/3 楼，出现「打开：引用」入口，受限摘录只出现在作者视图。点击第 2 楼引用后组件向模拟 API 请求对应原楼，测试源 `docs/worklog/l184/inline-quote-widget-test.dart`，服务已关闭。这不是 Android/iOS 真机测试；L169 原工程仍暂停，附件兼容缺口仍存在，不能据此部署。

### L184-AR 后全站回归（2026-11-29）
- `uv run --locked --no-sync pytest -q`：622 passed，1 条既有 FastAPI/Starlette 测试客户端依赖弃用提示，778.99 秒；该进程收集后新增的引用权限缓存断言另在 `tests/test_inline_quotes.py` 专项 12 passed 中通过。运行期间存在其他本地测试和 Flutter 组件构建，耗时不作性能基准。此结果不代表真机、CC98 登录态对照或发布条件完成。

### W3-03/05/08 表情与附件插入保留选区（L184-AT，2026-11-29）
- 状态与范围：本卡阶段完成。此前表情及附件插入在选中文本时调用浏览器 `insertText`，会直接替换选中文字；图片、文件和表情均受影响。格式按钮原先按选区包裹文字，表格、公式键盘及正文引用已有保留选区的插入流程。
- CC98 参考：`Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/utility.ts` 第 20–52 行根据 `selectionStart`/`selectionEnd` 生成新值；其中表情会替换选区。依据用户明确的「格式作用于选区，插入内容落在光标处」及避免意外删字的需求，本站插入类操作选择保留文字并在光标端插入；无直接复制上游代码。
- 变更：`static/editor-emoji.js` 和 `static/file-upload.js` 在插入前依据选择方向折叠到光标端，仍使用浏览器原生撤销历史；`templates/editor_math.html`、`templates/image_upload.html` 更新静态资源版本，避免读取旧脚本。未改附件、表情格式与服务器权限。
- 数据与复现：`%TEMP%/community-l184-insert-selection-v1.sqlite` 独立合成库、127.0.0.1:18961、用户乔北和讨论 102；`docs/worklog/l184/insert-selection-probe.js` 在修改前证明插入文本附件与表情都会删除「被选文字」，修改后两项均保留。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_file_uploads.py tests/test_editor_emoji.py tests/test_editor_formatting.py tests/test_plain_reply_editor.py tests/test_reply_visible.py`，56 passed、1 条既有测试客户端弃用提示；`node --test tests/test_emoji_compat.cjs` 为 1 passed；两份修改脚本 `node --check` 通过。此前全站 622 项结果早于本卡 JS 变更，不作为本卡全站复验。
- 浏览器：Chromium 158、Firefox 159 各 1100×844 和 390×844，`insert-selection-browser.js` 检查文字和图片附件、键盘表情的前向及反向选区、撤销重做、刷新后恢复、公式和图片预览、发表及附件下载；`insert-selection-entries.js` 补验发主题与引用回复入口的反向选区及撤销。截图 `insert-selection-{chromium,firefox}-{1100,390}.png`；模拟视口不等同真实手机和中文输入法测试。
- 遗留：真实设备、输入法及整体 W3 验收仍待完成；无部署。独立 18961 服务及本卡浏览器已关闭，合成数据、脚本和截图保留。

### W3-04/05 附件变化与预览失效（L184-AU，2026-11-29）
- 状态与范围：本卡阶段完成。旧版在预览中移除图片后仍显示已加载的旧图片，在预览中点「插入正文」则提示无法复制的附件链接；预览请求期间修改附件也没有使请求过期。
- CC98 参考：`Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 第 178–216 行的源码状态、预览切换和上传完成后插入；本站预览由服务端异步生成，使用现有代次核验补充附件状态失效规则，未复制上游代码。
- 变更：`static/content-preview.js` 监听本篇新旧附件草稿状态，附件变化时取消未返回预览、清空旧预览并返回编辑，保留源码；`static/file-upload.js` 在预览状态下提示先返回编辑。`templates/math_assets.html` 与 `templates/image_upload.html` 更新资源版本。
- 验收：`%TEMP%/community-l184-preview-attachment-v1.sqlite`、127.0.0.1:18960，合成用户乔北、主题 102。`preview-attachment-probe.js` 修改前复现旧图仍显示和插入提示不准确，修改后旧图及旧预览均清除。Chromium 158、Firefox 159 各 1100×844/390×844 经 `preview-attachment-browser.js` 验证移除、新增、旧版图片草稿移除、刷新保留正文、模拟延迟预览期间移除、重新预览、发表与附件下载；截图 `preview-attachment-{chromium,firefox}-{1100,390}.png`。旧版图片移除使用合成不存在的暂存 ID，验证 404 幂等移除及前端状态，并非真实历史用户草稿。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_editor_media.py tests/test_editor_formatting.py tests/test_file_uploads.py tests/test_editor_emoji.py tests/test_reply_visible.py` 61 passed、1 条既有依赖弃用提示；两份修改脚本 `node --check` 通过。复跑 L184-AT 插入脚本时，初次因旧合成库积累的未使用附件超过配额失败；换新建 `%TEMP%/community-l184-insert-selection-v2.sqlite` 后双浏览器两宽度通过，未删除旧测试数据。此前全站 622 项结果早于本卡 JS 变更，不代表本卡全站复验。
- 遗留：真实手机、中文输入法、生产数据及整体 W3 验收仍待完成；未部署。18960/18961 服务与本卡浏览器已关闭，合成数据和证据保留。

### W3-03/04/08 表情与网址边界（L184-AV，2026-11-29）
- 状态与范围：本卡阶段完成。原先直接粘贴的 HTTP(S) 网址如果含已知 `:emoji[...]`，会被拆成不完整链接和表情；另外括号结束的网址紧接表情或正文引用时，先前的宽泛边界会误把标记当成网址。
- 参考：`Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/emoji.tsx` 的分组选择和 `utility.ts` 的光标插入；本次使用本站既有 `linkify-it-py` 识别网址实际边界，未复制上游源码。依赖来源和许可见 `third-party/linkify-it-py.md`。
- 变更：`site_app/textutil.py` 复用带缓存的网址边界判断，保留网址内表情/楼层标记，括号外标记继续渲染；代码中大量网址不会错误禁用后续正常链接。`static/editor-emoji.js` 在网址尾部插入表情时自动补空格；相同的引用插入检查改为从光标向前线性查找，避免特殊长文本上正则多次回溯。两脚本版本在 `templates/editor_math.html` 更新；正文源码仍是作者输入。
- 兼容：网址内紧贴的表情标记现在作为网址的一部分；已发表旧帖如曾利用这种写法在网址后直接显示表情，阅读效果会变化，可在标记前加空格。冻结基线 `community-local-baseline@7db30a2` 的只读合成旧库 23 条公开正文对照未变化，不能代表真实历史库。小程序现有读取模型接隔离 API 检查完整地址及复制入口、表情替代文字和访客不可见受限文字；脚本 `emoji-url-mini.cjs`，不是微信真机。
- 验收数据：`%TEMP%/community-l184-emoji-url-v1.sqlite`、127.0.0.1:18959，合成用户乔北和主题 102。失败先行测试复现网址被拆、括号后表情消失和代码内网址过多导致后续网址失效；最终 `uv run --locked --no-sync pytest -q tests/test_editor_emoji.py tests/test_editor_autolinks.py tests/test_inline_quotes.py tests/test_editor_formatting.py tests/test_reply_visible.py tests/test_editor_media.py` 为 78 passed、1 条既有依赖弃用提示。全站回归结果另记。
- 浏览器：Chromium 158、Firefox 159，各 1100×844/390×844，`emoji-url-browser.js` 验证含标记的完整 URL、括号后的表情和引用、网址末尾按钮插入、撤销重做、刷新、公式、预览发表及访客权限；截图 `emoji-url-{chromium,firefox}-{1100,390}.png`。`emoji-url-stress.js` 对 45,000/45,001 字符固定合成文本各测一次，从点击事件到输入事件的微任务记录为 Chromium 7.4–12.3 ms、Firefox 4–8 ms；两浏览器和其他测试并发，非输入法、真机或 CC98 对照。`emoji-url-performance.cjs` 中 49,501 字符重复协议样本的旧正则约 155 ms、线性版本约 0.03 ms，单次本机测量；Python `emoji-url-performance.py` 的 45,600 字符混合网址与标记约 117 ms，非生产压测。
- 全站回归 `uv run --locked --no-sync pytest -q`：632 passed、1 failed，失败为并行 L188 问题库车道的 `test_internal_page_displays_metadata_only_for_matching_source`；该项随后单独重跑 1 passed。运行期间 L188 正在改动，且启动后又开始 L184-AX，不足以证明当前全站通过；需在相关车道稳定后重跑，不修改 L188 文件。
- 遗留：真实历史库、真实中文输入法和手机、CC98 登录态同条件性能对照仍未完成；未部署。18959 服务及本车道浏览器已关闭，隔离数据和证据保留。

### W3-04/05 待发表附件预览（L184-AX，2026-11-29）
- 状态与范围：本卡阶段完成。原预览仅将未发表图片的 `src` 转为私有暂存地址，图片链接及 PDF/TEX 等链接仍指向尚不存在的公开附件地址，点击得到 404。
- 参考：`Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 第 185–216 行的预览切换及上传完成插入；本站复用现有 Markdown 投影、附件暂存和服务端鉴权，没有复制上游代码。
- 变更：`writes.py` 的已有私有暂存读取端点扩展到已验证的 PDF/DOCX/TEX/ZIP 等附件；仍按用户、有效期和未消费状态核验，保留 `private, no-store`、`nosniff`、`CSP sandbox` 和同源资源策略。PDF 与图片使用 inline 内容处置，其他文件下载。`content-preview.js` 只对本表单已绑定暂存 ID 改写预览链接与图片地址，图片/PDF 在新标签打开以保留编辑框；源码和发表后的公开路径不变。`math_assets.html` 更新资源版本。
- 自动检查：4 组 PDF、TEX、DOCX、ZIP 暂存读取在修改前均失败；修改后覆盖本人、访客、其他用户、过期和发表后失效以及响应安全头。`uv run --locked --no-sync pytest -q tests/test_file_uploads.py tests/test_user_image_upload.py tests/test_reply_visible.py tests/test_pending_reply_review.py tests/test_editor_media.py` 为 78 passed、1 条既有依赖弃用提示；脚本 `node --check` 通过。AT/AU 预览链接期望随新地址更新后，在独立 v3/v2 合成库经两浏览器两宽度复验通过。
- 浏览器：`%TEMP%/community-l184-mixed-acceptance-v1.sqlite`、合成账号与主题 5001、18958，使用 Pillow 生成的真实一页合成 PDF。`draft-file-preview-browser.js` 在 Chromium 158 和 Firefox 159 各 1100×844/390×844 验证 PDF 的 inline 响应、TEX 实际下载、图片链接、访客与其他账号拒绝访问及正文保留。Chromium 点击链接后在新标签的内置查看器显示 PDF，截图 `draft-file-preview-pdf-chromium-{1100,390}.png`；Firefox 无头环境选择下载而非显示查看器，真实 Firefox 与设备配置仍待验。首次 Firefox 因将下载当作导航而中断，核对响应及下载后按实际行为修正测试；测试暂存文件已移除。
- 当时发现：受限楼层在未解锁时，正文里手写或插入的附件链接仍暴露文件名和地址，尽管附件字节受保护；后由 L184-AY 修复并复验。真实设备、DOCX/TEX 的网页预览和部署待验。

### W3-10 单帖混排验收（L184-AW，2026-11-29）
- 范围与参考：使用 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor` 的整篇源码、预览、工具栏和表情分组流程，验收本站已有 Markdown 和 KaTeX，没有复制上游代码或新增依赖。
- 在独立 `%TEMP%/community-l184-mixed-acceptance-v1.sqlite`、18958 和合成账号下，Chromium 158、Firefox 159 各在 1100×844、390×844 的四个新主题中，经网页实际发表并审核包含中文、行内及块公式、原楼引用、表情、图片/PDF 和 Bili 第 2 P 的回复，检查刷新恢复、预览、发表、待审与公开。播放器请求由本机桩响应，仅验证分 P 地址及页面流程，不能证明公网 Bili 播放成功。PDF 为 Pillow 生成的一页真实 PDF，手机宽度模拟不等于真机或真实中文输入法。
- 首轮发现访客虽不能下载受限附件，正文仍暴露文件名和链接；AY 修复后 `restricted-attachment-link-browser.js` 在同一数据上对访客、未回复、待审、公开回复、作者、站务、系统引用及正文引用复验通过。`mixed-acceptance-mini.cjs` 使用隔离 API 检查现有小程序读取模型的混排、公式、引用、表情替代文本、分 P、附件和权限，非微信真机。独立脚本、截图在 `docs/worklog/l184/`。

### W3-09/10 受限附件正文与引用（L184-AY，2026-11-29）
- 原缺陷：未解锁用户虽无法读取附件字节，但从楼层 `sourceMarkdown`、链接标签、普通/正文内引用和旧搜索索引可能得知本楼关联附件名称或标识。
- 在服务端对未解锁内容统一投影，遮盖本楼附件的标准链接及标签、实际文件名和常见编码的标识；公开文字保留，作者、站务、公开回复者保留完整原稿。系统引用、正文内引用、审核及搜索匹配使用相同投影；旧索引结果也即时再核验。附件元数据仍批量查询，不把内部状态字段暴露给 API。因为当前上传不能判定附件属于哪段，只要本楼含受限区，本楼附件整体受限；作者在公开文字中明确写出的任意别名无法自动判密。详见 `docs/editor-syntax.md`。
- `uv run --locked --no-sync pytest -q tests/test_reply_visible.py tests/test_inline_quotes.py tests/test_quote_permissions.py tests/test_search_web.py tests/test_discussion_window.py tests/test_file_uploads.py tests/test_moderation_withdrawal.py tests/test_editor_formatting.py tests/test_editor_media.py`：140 passed、1 条既有依赖弃用提示；此后增加全编码 ID 及 HTML 实体分隔符的边界用例，单项 1 passed。覆盖旧索引、撤下附件、跨行及嵌套标签、重叠链接、权限撤回、公开回复及引用。首轮浏览器断言将公开表情资源与同名上传图片混淆而误报；修正测试后仍逐项核对所有附件 ID、API 中的文件名及独立 PDF 名称。
- 网页全站 `uv run --locked --no-sync pytest -q`：666 passed、1 条既有依赖弃用提示，耗时约 350 秒；运行时其他车道可能仍有并行工作。全编码 ID 用例在本次收集之后添加，另行单项通过，不能计入 666。18958 隔离服务与本车道两个浏览器已关闭。
- 合成性能观察：`restricted-attachment-link-performance.py` 的 38,700–45,003 字符样本单次约 0.85–61.64 ms；`long-thread-query-audit.py` 使用只读合成 100/1000 楼数据库，窗口查询均为 9 条 SQL、其中附件 1 条。1000 楼第 70 楼 1/20/50 条窗口的 20 次中位数约 1.031/1.694/2.723 ms；均是本机和并行测试条件下样本，不代表生产压测。
- 操作事故：重启验收服务时误用了 `DATABASE_PATH` 而不是 `COMMUNITY_DB`，短暂打开 `community-web/var/community.sqlite` 并执行 `init_db` 和默认演示种子检查，随后立即停止。该库修改时间发生变化，启动路径可能执行结构迁移及 `INSERT OR IGNORE`；当前有 7 个用户、`PRAGMA quick_check` 为 `ok`，但没有事故前快照，不能证明具体数据未变。未对该库做回滚或删除；后续服务改用显式隔离数据库，所有浏览器和小程序复验均在隔离库进行。
- 遗留：真实历史数据、跨端设备和缓存、CC98 登录后同条件性能及部署仍待验；旧代码直接接新库会泄露受限内容，不得据此部署或回退。

### W3-09/W5-08 受限附件与提及通知（L184-AZ，2026-11-29）
- 对照 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 的提及插入及本站公开通知流程，沿用本地服务端通知与权限规则，没有复制上游代码。原实现解析公开提及时只去除回复后可见正文，而未应用 AY 的附件投影：如受限附件名为 `@wei-wei.tex` 且作者在公开文字中写出该名字，会向该用户误发提及；正文更正后也可能保留原提及通知。
- `publication_notifications.py` 在公开发表及更正后的旧通知核对时复用 `visible_post_source`；保留真正公开的提及、事务和去重逻辑。两项回归在修改前复现失败，修改后通过；另测待审通过后的相同边界。
- `uv run --locked --no-sync pytest -q tests/test_mention_notifications.py tests/test_reply_visible.py tests/test_notification_inbox.py tests/test_pending_reply_review.py tests/test_inline_quotes.py`：67 passed、1 条既有弃用提示；运行开始后增加的待审通过用例单项 1 passed。随后对当前代码执行全站 `uv run --locked --no-sync pytest -q`：672 passed、1 条既有弃用提示，耗时约 351 秒；其他车道并行期间的结果以此次实际运行时的工作区为准。
- 独立新库 `%TEMP%/community-l184-notification-visibility-v1.sqlite`、18957；`restricted-attachment-notification-browser.js` 在 Chromium 158、Firefox 159 各 1100×844/390×844 实际上传含用户名的合成 TEX 文件、发表回复并检查访客正文与两个收件者的通知接口和通知页面：被遮盖的文件名不产生提及，公开提及仍有通知。截图 `restricted-attachment-notification-{chromium,firefox}-{1100,390}.png`；无头宽度模拟不代表移动真机。首页控制台只见既有 favicon 404。独立服务和浏览器已关闭。
- 历史已经发送的误提及不会自动批量撤销；后续相关楼层经更正时会重核。真实历史数据、跨服务缓存及设备仍待验，未经部署。

### W3-08/10 Bili 公网分 P 播放（L184-BA，2026-11-29）
- 参考 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/buttonConfig.json`：Bili 接受 AV/BV 号及分 P，默认第 1 P。本站沿用现有 `[bili]`、播放按钮和原站回退链接；本卡未修改产品代码或复制上游代码。
- 纠正先前样本的证据范围：`BV1bU4y1c7it` 实际只有 1 P，AW 使用的第 2 P 是本地播放器桩，只能验证参数处理，不能证明真正的分 P 播放。本卡用 `bili-cli` 公开详情及其 `bilibili_api` 后端只读分 P 数据，核实公开课程 `BV1eY4y1W7Gd`（`av640417617`）有 27 P；首次查询 CLI 因 Windows GBK 输出编码失败，设置 `PYTHONIOENCODING=utf-8` 后成功。第 1/2 P 当时的 CID 分别为 `33401471275`/`33401604952`。
- 独立新库 `%TEMP%/community-l184-bili-live-v1.sqlite` 和 18956；Windows 上的无头 Chromium 158 与 Firefox 159，各用 1100×844 和 390×844 独立浏览器上下文，在网页回复编辑器输入真实 BV 第 2 P 和 AV 默认第 1 P，整篇预览、公开发表、点击播放器和打开原站。未替换真实播放器或媒体响应：两浏览器两宽度的预览第 2 P、发表后第 2 P 与默认第 1 P 均取得画面，视频 `currentTime` 超过 1 秒、`readyState=4` 且无媒体错误；抓取播放器发出的 `playurl` 请求并与上述 CID 对上，证明不是只检查 URL 参数。
- 另在各次真实播放之后，针对播放器入口单独模拟 HTTP 403：原站链接仍可见，点击导航到 `www.bilibili.com/video/BV1eY4y1W7Gd/?p=2`。这验证了本机模拟拒绝时的回退，不代表所有受限视频的实际策略。`bili-live-browser.js`、`bili-live-{chromium,firefox}.txt` 及 `bili-live-{chromium,firefox}-{1100,390}.png` 位于 `docs/worklog/l184/`，原站内容仅用于本地测试。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_editor_media.py` 为 14 passed；上次网页全站 672 passed，且本卡未修改产品代码。18956 与本卡浏览器已关闭。真实手机、其他视频的地区/权限/登录状态及较长时间播放仍待验；不可把无头窄屏等同真机。

### W3-10 Android 模拟器浏览器与输入法（L184-BB，2026-11-29）
- 使用仅为本卡创建的 `%TEMP%/community-l184-android-browser-v1` AVD、独立 ADB 5039、模拟器端口 5560/5561，Android 15、Google APIs x86_64、1080×1920 / 420 dpi、Android Chrome 124.0.6367.219；站点 `10.0.2.2:18955` 使用独立合成 SQLite。未打开或修改原有 `app01-poc`，也未修改 L169 App。模拟器提示无互联网，但本机隔离站可达。
- 从网页回复入口输入中文、插入表情、按需打开 MathLive 数学键盘并点击 `x`、直接输入 LaTeX，刷新后恢复草稿并检查两处公式与表情的整篇预览。使用 Android 系统 DocumentsUI 从 Downloads 真实选择合成 PDF，预览中核对 PDF 暂存响应、正文内原楼引用，再发表并从公开楼层读回公式、表情、引用及 PDF；脚本 `android-browser-{editor,attachment,publish}.js`，截图与输出在同目录。部分动作由独立 CDP 连接自动操作；宽度为手机模拟环境，非实体手机。
- 在该独立 AVD 的 Gboard 添加简体拼音，通过 ADB 注入触摸分别输入 `zhongwen`、`shuxue` 并点击候选词，网页得到「中文数学」；在同一回复插入表情、刷新恢复、预览与发表。事件记录仅见 `input`，`isComposing=false`，未观察到网页 composition 事件，不能把候选提交当作组合事件已验。过程及初次测试脚本修正详见 `docs/worklog/l184/android-browser-ime-steps.md`。
- 起初 Android Chrome 124 对 PDF inline 响应弹出下载提示而非站内显示；L184-BC 实现后同一设备实际显示暂存 PDF 和发表后 PDF，并验证中文三页文档翻页、放大及大图。模拟器及测试站已关闭，临时 AVD、合成数据和证据保留。浏览器版本、输入法、网络及实体手机差异仍待验。

### W3-05/10 手机 PDF 站内阅读（L184-BC，2026-11-29）
- 问题与参考：Android Chrome 124 不直接显示原来的 inline PDF。CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/buttonConfig.json` 提供附件入口；本站沿用原暂存和公开附件鉴权、新增站内阅读页，未复制 CC98 代码。预览/发表后的 PDF 链接指向站内阅读，原附件内容路径和下载入口保留；不含 JavaScript 时公开附件列表仍提供站内阅读与下载。
- 阅读页使用 Mozilla PDF.js `pdfjs-dist@6.5.438` legacy 显示层及 worker，Apache-2.0 和各资源子许可随代码保存；官方 npm 包 SHA-512 已核对，上游三个 `.mjs` 仅改名为 `.js` 以修正本机静态服务 MIME，字节逐项对照一致。来源、版本、许可和安全公告见 `site_app/static/vendor/pdfjs/README-community.md`。该版本高于 2024 和 2026 年上游公告的修复版本；不加载 PDF 脚本管理器，关闭 XFA、eval 和批注交互，CSP 限制脚本来源。
- 公开与暂存阅读页分别复用原附件访问规则，只查文件长度/元数据而不在每次翻页鉴权时读取整个 PDF；页面和内容均不缓存。作者、站务、已公开回复者、访客及未解锁者使用原权限，暂存过期、发表、移除和公开楼层撤回后再次访问失效。翻页和页面重新可见时重新核对访问；已显示给原授权者的数据无法从其设备上撤回。原 API 输出和下载路径不变。
- 视觉及安全：逐页渲染、上一页/下一页、缩放与原文件下载，最终画布上限约 600 万像素；采用 PDF.js 图像缩放设置而非直接丢弃超大图。早期尝试 `maxImageSize` 加严格解析时，4100×4100 大图仍被静默跳过；后改用上游 `canvasMaxAreaInBytes`，红/蓝测试图在 Chromium、Firefox 和 Android Chrome 的画布中心均读到蓝色像素 `[1,0,128,255]`。损坏 PDF 显示错误并保留下载；含 PDF 脚本弹窗动作的合成样本未触发弹窗。该图像设置不等于所有解码过程的严格内存上限，也不能证明所有复杂 PDF 均保真。
- `pdf-preview-browser.js` 在 Chromium 158、Firefox 159 各 1100×844/390×844 用三页中文及公式合成 PDF 走暂存预览、翻页、125% 放大、移除后原页面失权清空、发表后正文链接和原下载路径；真实 Android Chrome 124 同样核对中文页与大图。首份多页样本因生成时终端编码导致原 PDF 已含问号，发现后改用 Unicode 转义重新生成并通过独立文本提取核实，使用 v2 样本重跑。`pdf-preview-security-browser.js` 的大图、损坏文件及脚本动作样本经两浏览器检查；脚本、截图及日志在 `docs/worklog/l184/`。
- 权限、附件及媒体专项 `uv run --locked --no-sync pytest -q tests/test_pdf_preview.py tests/test_file_uploads.py tests/test_public_attachments.py tests/test_reply_visible.py tests/test_editor_media.py` 为 75 passed、1 条既有依赖弃用提示。最后代码调整后，全站 `uv run --locked --no-sync pytest -q` 为 682 passed、1 条既有弃用提示，耗时约 365 秒；其他车道并行工作，以当次实际工作区为准。独立服务、浏览器及 AVD 已关闭。
- 遗留：当前站内阅读仅渲染画布，不提供 PDF 文字选择、无障碍文本层、批注或 PDF 内链接；待审附件仍使用原路径，具体预览取决于浏览器。Mozilla 当前对 legacy 构建列 Chrome 125+，Android Chrome 124 虽在本样例通过，不是上游保证的支持范围。复杂 PDF、真实手机及部署前安全/性能复核仍待完成。

### W3-05/10 待审回复 PDF 站内阅读（L184-BK，2026-11-29）
- 问题与参考：BC 后待审回复附件仍直接打开原文件，部分浏览器会下载。再次核对 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/buttonConfig.json` 的附件入口；未复制上游代码，沿用本站 PDF.js 阅读器及待审回复权限。
- 作者的“我的发表”和站务的回复审核页为 PDF 增加站内预览，原下载入口不变。预览页和原字节读取复用同一待审权限查询：检查当前账号、作者或站务身份、主题及社区可见性、回复与附件状态；只读取元数据与长度，翻页及页面重新可见时再次核对。审核通过或撤下后旧待审地址失效，已授权展示的数据不能从设备撤回。待审主题附件未在本卡改动。
- 浏览器：独立 `%TEMP%/community-l184-pending-pdf-v1.sqlite`、127.0.0.1:18945，Chromium 158 和 Firefox 159 各在 1100×844、390×844，以真实三页中文合成 PDF 从网页上传、提交待审、分别以作者与站务打开预览、翻页；验证访客拒绝、审核通过后旧画面清空和公开预览可访问。脚本及四张截图 `docs/worklog/l184/pending-pdf-browser.js`、`pending-pdf-{chromium,firefox}-{1100,390}.png`。这是桌面浏览器模拟宽度，并非真机。
- 专项 `uv run --locked --no-sync pytest -q tests/test_pdf_preview.py tests/test_pending_reply_review.py tests/test_reply_visible.py tests/test_file_uploads.py` 为 66 passed、1 条既有依赖弃用提示；之后增加站务撤权和异常楼层边界，PDF 专项 5 passed。`node --check site_app/static/pdf-preview.js` 通过。直接全量运行时，测试收集遇到并行 L188 的 `test_research_body_math_scan_l188.py` 引用尚不存在的 `scripts.research_body_math_scan_l188`；该脚本随后出现，单独测试 1 passed。排除此文件的回归 714 passed、3 failed、1 条既有依赖弃用提示，三处失败均为并行问题库代码变动期间的内部档案/审核/筛选测试，随后三项单独重跑均通过；不据此认定当前工作区全量通过，未改动该车道。
- 遗留：待审主题附件、PDF 文字层及复杂 PDF、真实手机、跨端和部署仍待验。18945 与本卡浏览器已关闭；隔离数据和证据保留。

### W3-05/10 待审及退回主题附件阅读（L184-BL，2026-11-29）
- 范围与参考：CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/buttonConfig.json` 的附件工具和 `Components/Topic/Topic-TopicManagement-v2.tsx` 的主题管理及状态反馈；本站使用自身待审与修订流程，没有复制上游代码。
- “我的发表”为待审和退回修改的本人主题提供附件下载，PDF 可站内阅读；主题审核页为站务提供 PDF 站内阅读。作者与站务的原文件和预览共用服务端鉴权，分别检查作者、当前站务权限、首楼及附件状态；站务权限撤销、作者账号关闭、附件撤下后立即拒绝。主题退回期间作者可继续查看，站务待审入口失效；重投后恢复站务预览，通过后两个待审入口失效，公开附件按原公开权限读取。现有站务附件接口增加当前站务及有效编号检查，原内容类型、下载路径和安全响应头保留。
- 浏览器：独立 `%TEMP%/community-l184-topic-pdf-v1.sqlite`、127.0.0.1:18944，Chromium 158、Firefox 159 各在 1100×844/390×844，从网页实际上传三页中文 PDF 并提交主题，作者和站务预览、站务退回、作者继续翻页并重投、站务审核通过，再核对待审地址失效及公开地址可用。脚本、记录和四张截图在 `docs/worklog/l184/topic-pdf-*`；桌面视口模拟不代表实体手机。
- 自动检查：`uv run --locked --no-sync pytest -q tests/test_pdf_preview.py tests/test_user_image_upload.py tests/test_governance.py tests/test_file_uploads.py tests/test_reply_visible.py tests/test_pending_reply_review.py --tb=short` 为 124 passed、1 条既有依赖弃用提示；`node --check site_app/static/pdf-preview.js` 通过。前卡排除并行 L188 一项后的全站结果为 714 passed/3 failed、失败项各自重跑通过；本卡修改后的全站未重跑，不能按前卡结果视为全绿。
- 遗留：PDF 文字及无障碍文本层、复杂 PDF、真实手机、跨端和部署待验。18944 与本卡浏览器已关闭；隔离数据和证据保留。

### W3-05/09 PDF 预览换号保护（L184-BM，2026-11-29）
- 问题与参考：后台页面在重新鉴权等待期间保留旧 PDF 画布与文件名。核对 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 上传和预览状态；本站按自身受限附件规则实现，没有复制上游代码。
- `pdf_preview.html`、`pdf-preview.js/css` 在页面隐藏、离开和窗口重新获得焦点时隐藏文件名、下载入口及页面并清除画布；返回后使用当前账号重新核验，取消旧请求和旧渲染，防止晚到结果覆盖新状态。核验请求 10 秒超时，失败可重试；内容已送至设备时不能通过页面隐藏撤回。修复隐藏容器测宽为零导致恢复后 PDF 变成 600px 的问题，使用当前阅读区域宽度计算。
- 浏览器：独立 v1/v2 合成库、18943/18942，Chromium 158 和 Firefox 159 的 1100×844/390×844，经网页上传后在真实隔离账号间切换；合成页面隐藏/显示、焦点和页面缓存事件，并延迟或中断核验，检查文件名、画布、旧结果、重试及恢复后宽度。390px 的实际挂起请求在约 10,046/10,067 ms 提示并可恢复。多页、暂存移除、公开、待审回复与主题退回重投通过后的浏览器流程均复验；损坏、大图和动作脚本 PDF 在两浏览器复验。脚本、截图及测试期间隔离暂存额度满的处理见 `docs/worklog/l184/pdf-session-results.md`。
- 自动检查：最终 `node --check site_app/static/pdf-preview.js` 通过；`uv run --locked --no-sync pytest -q tests/test_pdf_preview.py tests/test_public_attachments.py tests/test_file_uploads.py tests/test_reply_visible.py tests/test_pending_reply_review.py --tb=short` 为 74 passed、1 条既有依赖弃用提示。此卡只改前端与模板，本卡后未重新跑全站；上一轮并行车道中的全站结果见 BK。
- 遗留：本轮页面生命周期由脚本触发；实体手机、不同浏览器真实前后台和缓存行为仍待验。PDF 文字层与复杂文件保真仍未完成，未部署。18942/18943 服务及本卡浏览器已关闭，隔离库和证据保留。

### W3-03/04/10 缩进代码与源码保存（L184-BN，2026-11-29）
- 问题与参考：四空格或制表符缩进代码中的 `$$` 和 `\(...\)` 原先可能被解析为公式；主题、回复、修订和更正写入时还会去掉正文首尾空白，使首行缩进代码在预览和发表后不一致。核对 [CommonMark 0.31.2 缩进代码规则](https://spec.commonmark.org/0.31.2/#indented-code-blocks) 和 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/utility.ts` 的源码插入；本站使用既有 Markdown 解析器，没有复制上游代码。
- `textutil.py` 复用已有 `markdown-it-py` 块解析识别缩进代码及列表、Markdown 引用中的代码围栏，并与原公式、围栏及行内代码按源位置区分；使用原有 `code` 结构和转义渲染。普通段落续行不会被错误转成代码，真正的块公式中缩进行仍作为公式。`writes.py` 保存收到的完整正文，仍拒绝纯空白；只改缩进的更正允许提交。保留的 Markdown 解析依赖和两个 MIT 许可见 `docs/third-party/markdown-it-py.md`。
- 验证：首次复现缩进代码被误认公式及发表时首行空格被裁掉，新增失败先行测试。性能优化前全站 745 passed，优化后全站 750 passed；随后发现 U+2028/U+2029/U+0085 被 Python 的 `splitlines` 当作额外行，导致 Markdown 块偏移错误，新增 3 个失败先行用例并改为只按规范化的换行符计数。最终相关专项 199 passed；`uv run --locked --no-sync pytest -q --tb=short` 全站 754 passed、1 条既有依赖弃用提示，420.09 秒。冻结旧版生成的 23 条合成公开帖子解析对照未变化，不代表真实历史库。修改后的缩进代码和嵌套围栏会有意改变旧帖原先的错误显示，但保存源码不变。
- 性能：40,000 字符、2,500 组交替代码和普通段落的本机合成样例暴露重复扫描，调整为复用下一匹配后单次从约 3,444ms 降到约 201ms；不是并发压力或 CC98 同条件比较，脚本 `docs/worklog/l184/indent-code-performance.py`。
- 浏览器：独立 `%TEMP%/community-l184-indent-code-v1.sqlite`/v2/v3、18941/18940/18939，Chromium 158、Firefox 159 各 1100×844/390×844 验证普通/引用回复、源码草稿恢复、预览与发表一致、访客受限投影，以及主题退回、修订、重投和通过；Unicode 修复后在 v3 用含 U+2028 的回复和修订重跑。小程序读取模型接隔离 API 核对访客、未回复、待审、已公开回复、作者和站务；Flutter 3.50.1 对原 App 只读副本的访客/作者两宽度组件测试 4 项通过。脚本、合成响应与截图见 `docs/worklog/l184/indent-code-results.md`。
- 遗留：列表和 Markdown 引用块本身的容器排版未全部实现；真实历史数据库、微信/App 与移动浏览器真机、CC98 登录态同条件性能和部署仍待验。18939–18941 与本卡浏览器已关闭，隔离数据及证据保留。

### W3-09/10 讨论页受限内容重核（L184-BO，2026-11-29）
- 问题与参考：公开回复撤下、原楼更正或跨标签换号后，新请求会按权限重新投影，但已打开的讨论页仍可能显示旧正文、引用与附件。对照 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/Topic/Topic-ReplyContent.tsx` 及 issue 19 的服务端替换讨论；未复制上游代码。
- `main.py` 在同一读取事务里对当前会话和已授权的楼层源码、块、引用及附件计算摘要；相同窗口的只读重核请求只返回摘要和当前用户名，不返回正文。`discussion.html`、`discussion-guard.js` 与样式在后台、焦点、页面缓存恢复及会话变化时先隐藏旧楼层再核对；账号改变时继续隐藏，账号相同但投影改变时隐藏旧正文、引用和附件并保留未提交表单供复制。失败可重试；摘要及响应禁缓存，普通公开 API 和无 JS 首次阅读保持原流程。
- 验证：先以新测试复现旧页缺少重核；`tests/test_discussion_guard.py` 4 passed，覆盖授权投影、撤回、附件、筛选后仅剩正文内引用及来源变化；原权限专项合计 33 passed（其中本卡测试收集时为 2 项）。浏览器在独立 v1 合成库及 18938，Chromium 158、Firefox 159 各 1100×844/390×844 经真实网页发表回复、站务撤下、切号、切回、附件下载、失败重试、迟到响应和表单保留；另验无 JS 作者阅读。多标签生命周期用合成事件，非实体手机。完整脚本、结果及截图见 `docs/worklog/l184/discussion-guard-results.md`。
- 网页全站 `uv run --locked --no-sync pytest -q`：756 passed、1 条既有依赖弃用提示，392.45 秒；另两项筛选引用及附件测试在全站收集后添加，专项 4 passed，不能计入 756。`node --check site_app/static/discussion-guard.js` 通过。18938 服务及本卡浏览器已关闭，未部署。
- 限制：客户端隐藏不能撤回已交付内容；持续前台不轮询，禁用 JS 时只有新请求重新判断。真实设备、真实论坛、跨服务缓存及其他渠道待验。

### W3-09/10、W7-03 长帖受限权限查询（L184-BP，2026-11-29）
- 范围及参考：对照 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/Topic/Topic-ReplyContent.tsx` 和 issue 19 的服务端隐藏方式，未复制代码。本站以同次读取的读者 ID 和主题 ID 复用是否存在当前公开回复的查询，作者、站务和关闭账号仍优先单独判断；系统引用及正文内引用按原楼主题重判。缓存随读取结束丢弃，不能跨请求、账号或主题复用。
- 性能和兼容：998 个公开楼层的隔离合成样例中，普通读者完整读取的相同资格查询由 997 次降至 1 次；50 楼窗口由 50 次降至 1 次。16 组角色、楼数、窗口的前后 API 投影摘要一致。相同只读库与进程交替测量 20 次，未回复者完整读取中位数 139.472→45.209ms；不含 HTTP、浏览器、网络和并发，不代表线上或 CC98。脚本和原始结果见 `docs/worklog/l184/visibility-cache-results.md`。
- 验证：权限、跨主题引用、窗口和讨论页重核合跑 86 passed，1 条既有依赖弃用提示；全站收集后补充的关闭账号缓存边界单项 1 passed。Chromium 158 与 Firefox 159 的 1100×844/390×844 经网页实际公开回复、访客及未回复者核对、站务撤回唯一回复、旧页重核与刷新重锁；后台切换以合成焦点事件模拟。独立 18937 服务和本卡浏览器已关闭。
- 全站 `uv run --locked --no-sync pytest -q --tb=short`：769 passed、1 条既有依赖弃用提示，447.17 秒；收集后补充的关闭账号缓存断言另行单项通过，未计入这次全站结果。真实论坛、跨服务缓存、实体手机及 CC98 登录态同条件性能仍待验，未部署。

### W3-05/10 数学源码附件兼容（L184-BQ，2026-11-29）
- 参考 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 及 FriendsOfFlarum/upload 类型白名单；没有复制代码。数学社区原有文本清单缺少 Lean、Coq、Agda、Isabelle、Sage、Wolfram、Fortran 与 BibTeX，先行专项复现 10 处不支持。
- `file_uploads.py` 和 `image_upload.html` 增加 `.lean/.v/.agda/.thy/.sage/.wl/.f90/.bib`，新测试确保选择器与服务端白名单相同；沿用文本编码、NUL、单文件 20 MiB、身份与受限权限、沙箱及下载响应头。新格式及既有附件、权限专项 69 passed；整理测试导入后新格式专项 10 passed，各有 1 条既有依赖弃用提示。之前全站 769 项为本卡修改前结果，本卡未重跑全站。
- 使用独立合成库和 18936，经 Chromium 158、Firefox 159 各 1100×844/390×844 实际选择 8 个样例、上传、插入、刷新恢复、预览、发表、逐字节下载；首次脚本比较未考虑 HTML 表单的 CRLF，核对源码和附件后调整比较并重跑通过。小程序未修改的读取模型接四个实际隔离 API 楼层，8 类文件均保留并提示到网页版下载；小程序附件测试 14 passed。详见 `docs/worklog/l184/math-source-attachments-results.md`。
- 遗留：小程序及 App 真机未验，暂停的 L169 App 当前不显示 `text/plain` 附件；8 个文件占据窄屏预览前方，需要单独核查预览可发现性。18936 与本卡浏览器已关闭，未部署。

### W3-03/04/10 窄屏整篇预览位置（L184-BR，2026-11-29）
- 参考 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 中预览替换源码区的布局，未复制代码。本站此前预览位于附件清单后：390×844 和 8 个附件的合成回复中，首段顶部为 y=838、底部 y=899，几乎都在视口外；先行三个模板位置测试失败。
- 仅将 `compose.html` 与 `reply.html` 的既有预览区移至附件区之前，不修改预览接口、脚本或附件状态。主题、普通回复和引用回复在 Chromium 158、Firefox 159 的 1100×844 与 390×844 中各实测 8 个暂存附件、键盘预览、视口位置、返回焦点、草稿刷新及附件保留；窄屏普通回复额外模拟预览 503、保留正文及重试。两浏览器禁用 JS 仍可见三个入口源码与说明，并实际提交普通回复。
- `uv run --locked --no-sync pytest tests/test_editor_preview_position.py tests/test_math_source_attachments.py tests/test_editor_formatting.py tests/test_file_uploads.py -q --tb=short`：44 passed、1 条既有依赖弃用提示。截图及固定样例坐标见 `docs/worklog/l184/editor-preview-position-results.md`；本卡及 BQ 之后未重跑全站，先前 769 项属于 BP 代码。
- 局限：不同字体、放大、超长标题、实体手机软键盘与屏幕阅读器尚未测试。18935 服务及本卡浏览器已关闭，未部署。

### W3-03/04/10 小高度预览可见性（L184-BS，2026-11-29）
- 核对 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 的预览切换，没有复制代码。BR 后以 320×568 引用回复复测，首段顶部在 Chromium y=571、Firefox y=567，首行仍不可读；先行浏览器验收失败。
- `content-preview.js` 在切换预览成功后，仅当按钮仍在视口且焦点未转移到其他控件时，按需小幅滚动显示首行，同时保证按钮仍在视口；独立本人记录预览不受影响。慢请求期间用户滚到按钮以外时不主动拉回，源码、公式和附件数据不变；模板引用更新脚本版本。
- 验证：双浏览器在 320×568 和 390×360 覆盖主题、普通和引用回复、键盘焦点及源码恢复；320×568 的长公式及 CSS 200% 缩放能在自身区域横向滚动。延迟请求、用户离开、503 重试及旧响应失效均通过；双浏览器 1100×844/390×844 复验三个入口、8 附件和刷新恢复。短视口和 CSS 缩放不是实体手机软键盘或浏览器缩放。详见 `docs/worklog/l184/editor-preview-small-results.md`。
- 自动检查：`node --check site_app/static/content-preview.js` 通过，编辑器位置、格式与附件专项 44 passed；包含 BQ/BR/BS 的全站 `uv run --locked --no-sync pytest -q --tb=short` 为 783 passed、923.97 秒，均有 1 条既有依赖弃用提示。18934 及本卡浏览器已关闭，未部署。

### W3 Android 软键盘预览阶段记录（L184-BT，2026-11-29，暂停）
- 用户要求先推进其他部分，暂停编辑器后续验收。本轮先前在隔离 Android 15 模拟器的 Chrome/Gboard，用触摸输入拼音选择“中文”，实际打开预览并看到公式及引用；源码保留。只观察到已提交文字的 `input` 事件，未观察到组合事件，不将其当作组合事件验收。
- 本轮尚未执行草稿刷新、表情和发表，不宣称完整通过。环境、限制及截图见 `docs/worklog/l184/preview-ime-results.md`；专用站点、模拟器和 ADB 已关闭，未改产品代码。

### W4-06/W5-09 关注和收藏列表焦点（L184-BU，2026-11-29）
- 对照 CC98 桌面收藏及 PWA 关注分流，逐入口补验本站已有行为，未复制代码或修改产品代码。
- 独立合成库与站点 18932：Chromium、Firefox 的桌面及 390px 宽度均用键盘验证末页、模拟 500 重试、慢响应时不抢焦点、换号隔离及无 JS 原生翻页。关注和收藏自动专项 9 passed；详情与截图见 `docs/worklog/l184/social-focus-results.md`。
- 实体设备、屏幕阅读器和真实断网仍待验；站点与本卡浏览器已关闭，未部署。

### W5-05/W5-09 个人列表亮色对比度（L184-BV，2026-11-29）
- 先测出收藏、关注和通知页的亮色按钮、链接及提示对比不足；局部调整三页的主题变量和选中标签悬停色，保留既有视觉和暗色设置。
- 独立合成库及 18931；Chromium、Firefox 桌面和 390px、亮/暗、通知内容及空态、无效游标、键盘焦点、悬停和无 JS 样例通过；外观、关注、收藏和通知专项 12 passed。计算方法、截图及限制见 `docs/worklog/l184/social-appearance-results.md`。
- 未覆盖实体设备、屏幕阅读器及全站对比度；此前全站 783 项为本卡之前结果。浏览器与服务已关闭，未部署。

### W5/C14 社区帮助（L184-BW，2026-11-29）
- 新增公开 `/help`，从全站栏目及个人中心可进入，说明浏览与定位、发表及本机草稿、公式引用、最近阅读、审核更正和举报申诉；访客进入私人记录时先登录并回跳。按现有功能编写，不修改编辑器或公开 API。
- 隔离数据、Chromium/Firefox 的 1100/801/390px 和亮暗主题、键盘、访客登录回跳及无脚本手机导航通过；帮助、导航和个人中心专项 12 passed。源码参考、截图和限制见 `docs/worklog/l184/help-results.md`。
- 实体设备与屏幕阅读器仍待验；本卡后未跑全站。18930 和本卡浏览器已关闭，未部署。

### W5-02 我的发表换号保护（L184-BX，2026-11-29）
- 复现旧页面在跨标签换号后继续显示退回理由和待审回复；复用本站本人页面重核，换号后隐藏旧页面，原账号重新核验后仅显示未提交主题修订供复制，清空也视为修改，新标签重开使用新令牌。服务端授权与评论编辑器未改。
- 两浏览器桌面/390px 实测错误账号、断网、迟到响应、切换和找回；申诉及其他个人页面重验通过。专项两组合计 41 和 56 passed；详情见 `docs/worklog/l184/posts-session-results.md`。
- 已交付浏览器的内容不能撤回；禁用脚本、原标签刷新/关闭、真实设备和屏幕阅读器限制见回执。18929 与本卡浏览器已关闭；未部署，本卡后未跑全站。

### W5-07 更正审核通知回跳（L184-BY，2026-11-29）
- 修复楼层更正审核通知跳到投稿列表：新通知使用现有事件标识，旧通知按固定文案兼容识别；通知链接及已读回跳均到本人更正记录，主题审核仍到投稿列表。无数据库新增列，旧 API 字段不变。
- 两浏览器桌面/390px、真实生成的审核通知、历史通知、键盘、无 JS 和主题通知回归通过；通知与更正专项 47 passed，新增边界另 2 passed，站务及档案相关 80 passed。详见 `docs/worklog/l184/notification-target-results.md`。
- 小程序和暂停的 App 仍按旧逻辑打开原楼，跨端回跳与真机待验；18928 和浏览器已关闭，未部署，本卡后未跑全站。

### W5-07 小程序更正通知回跳（L184-BZ，2026-11-29）
- 服务端已读回执按可选参数返回目标类型，默认 API 不变；小程序收到更正审核类型后打开本人更正记录并保留已有草稿。旧服务不返回类型时保留原逻辑，未知类型不跳错楼。
- 小程序全量 417 passed/1 skipped，WXML/WXSS/JS 本地检查无错误；隔离 HTTP 与小程序页面逻辑联验通过，网页双浏览器两宽度核对；服务端专项 20 passed，新增 CSRF 边界后 4 passed。详见 `docs/worklog/l184/notification-mini-results.md`。
- 微信开发者工具 GUI、真实手机与暂停的 App 尚待验；18927 与浏览器已关闭，未部署，本卡后网页未跑全站。

### W5-07 小程序投稿审核通知回跳（L184-CA，2026-11-30）
- 已读回执可选返回投稿审核类型，小程序刷新并定位本人发表，避免退回主题跳到不可访问的原帖；默认接口及非审核通知行为保持，老版本兼容边界见 `docs/notification-targets.md`。
- 实际投稿退回的隔离接口及小程序页面逻辑联验通过；网页双浏览器两宽度直达通过，Chromium 桌面另验已读回跳。相关网页 38 项、最终目标专项 5 项、小程序全量 420 passed/1 skipped 和最终通知专项 17 项通过。微信 GUI 与真机仍待验；详见 `docs/worklog/l184/submission-notice-results.md`。

### W5-07 回复审核通知回跳（L184-CB，2026-11-30）
- 发现并修正 CA 对服务端通知类型的遗漏：回复审核通过通知也存在。新通知和历史通知分流至本人回复；网页账号核对成功后重试初始锚点，小程序刷新本人记录后定位回复区。旧版默认 API 不变，旧小程序需更新才能识别新类型。
- 双浏览器两宽度、无 JS 标读回跳、账号切换和重复核对通过；实际审核的隔离 HTTP/小程序逻辑联验通过。网页相关专项 44 passed，小程序全量 423 passed/1 skipped；微信 GUI、真机及 App 待验。详见 `docs/worklog/l184/reply-notice-results.md`。

### W21 PDF 阅读文字选择（L184-CC，2026-11-30）
- 复用本站 PDF.js 为逐页预览增加可选择文字层；文本提取失败仍可看画布及下载，隐藏、换号或失权时清除画布和文字。上游样式来源、版本、许可及哈希已记录。
- 双浏览器两宽度实际上传、暂存、发表、选取中文、翻页、缩放、撤权、待审作者及站务入口通过；Chromium 实测剪贴板。合成数学公式、旋转文字、HTML 状文本、损坏文件、大图、PDF 动作、提取失败及迟到响应均有样例；附件与权限专项 65 passed。公式提取顺序、扫描件、屏幕阅读器和真机限制见 `docs/worklog/l184/pdf-text-results.md`；未部署。

### W7-02 跨功能全路径前置联验（L184-CD，2026-11-30）
- 同一隔离站用 Chromium/Firefox 各桌面和 390px，串联搜索、关注、收藏、原楼引用、待审、审核、通知、回原楼及动态；访客、作者和站务权限路径通过，相关专项 80 passed。
- 默认演示 `stats_as_of` 冻结导致公开回复前后最近活动不变；本卡仅在隔离库关闭冻结时钟后确认实时活动更新，未改变产品默认值。真实历史库、新闻回链及 W7-01 前置仍未完成，不把本卡当作正式 W7-02 验收。完整数据、截图、初测失败及限制见 `docs/worklog/l184/journey-results.md`。

### W3 Markdown 基础列表（L184-CE，2026-11-30）
- 简单顶层有序和无序列表在预览及发表后按语义列表显示；原有 API 节点类型保持，小程序与旧 App 以带列表标记的段落回退。跨项标签、跨行公式、嵌套和超限列表保留旧解析路径，源码不变。
- Chromium/Firefox 两宽度预览、发表、访客遮盖及窄屏无 JS 通过；隔离 HTTP 小程序读取模型和旧 Flutter 390/1100 组件测试通过。网页相关专项 112 passed、23 条合成旧帖对照未变。真实历史库、真机与更复杂 Markdown 待验；详见 `docs/worklog/l184/list-markdown-results.md`。

### W7-03 全量研究库发帖性能（L184-CF，2026-11-30）
- 真实规模研究索引只读备份上，三次合成主题发表原为 5.8278／6.7127／6.4508 秒，其中全量索引重建占 5.7103／6.5395／6.3062 秒；改为复用既有单主题索引后，同条件为 0.0369／0.0270／0.0304 秒。测量不含浏览器、网络及并发。
- 发布、审核通过和正文更正事务更新单主题索引；撤下和恢复沿用既有增量路径。12,791 条文档和全文索引分别与全量重建摘要一致；自动测试覆盖发表、更正、审核、撤下恢复、隐藏正文和失败回滚。后来在同规模独立副本经真实应用接口更正、撤下及恢复，搜索结果同步并再次与全量重建摘要一致。全站 867 passed、1 skipped；详细环境、输入和限制见 `docs/worklog/l184/research-post-performance-results.md`。
- 此前隐式全量重建会顺带修复其他对象的旧索引，增量写入不再这样做；读取时仍重查权限，必要时保留显式全量重建。未部署，真实并发负载待验。

### 周二私有演示准备（L184-CG，2026-11-30）
- 只读取 L188 `verified-v53-after-card-parts` 静态备份，在新目录通过四库摘要、完整性及问题／题卡哈希关联检查后建立独立演示副本与合成账号。服务仅监听本机 `127.0.0.1:18965`，校园模式使用自签名本地证书；账号、验证码和数据均非正式校园环境，未修改 L188 原备份和运行服务。
- Chromium 桌面实走题号查找、真实问题原文／来源、阅读稿版本绑定意见、从问题发讨论、待审、独立站务通过、数学公式和问题回链。390px 检查问题、审校和讨论页面及整页宽度；同一真实数据副本的 Chromium 桌面和 390px 分别走过引用回复、待审、站务通过、原楼、通知、收藏和关注，390px 还经审核通知回本人回复并打开第 4 楼；真实手机未验。实际 HTTPS API 另核对重试幂等和作者通知。四库停写备份并恢复到新副本，恢复副本通过真实问题、审校意见和已发布讨论的应用读取；此次备份早于后续引用回复。
- 匿名内部页重定向登录、匿名 API 401、已验证非校内账号 403、未验证账号登录 403；**已验证普通校内成员仍可打开内部候选阅读稿**，与原方案 A0 的公开层角色边界不符。中文“几何”和 MSC 49 有结果，但“多气泡”样例未命中。自助数据导出尚未发现实现，真校园身份、实体设备、正式公开边界及安全回退未验。
- 启动方式、测试账号文件、操作步骤及逐项记录见 `docs/tuesday-demo/README.md`、`docs/tuesday-demo/acceptance.md`。当前仅供本机私有演示，不构成学院可访问环境或公开发布。

### A2 本人数据阶段性导出（L184-CH，2026-11-30）
- 新增个人中心 JSON 下载，只导出当前会话可导出的本人资料、投稿、更正、举报、申诉、关注、收藏、点赞及屏蔽；会话 CSRF、账号切换、读取后会话重核和可见性过滤阻止跨账号或撤权泄露。超过单次限制返回错误；文件和错误禁缓存。
- 附件字节、浏览器草稿、研究审校、通知、历史版本、新闻投稿、头像和外部系统尚未包含，页面和文件均列出缺项，不能把它作为完整个人数据导出。真实手机与屏幕阅读器未验，未部署。
- 自动专项 36 passed；最终代码在私有 HTTPS 副本上完成两个账号的 HTTP 联验，Chromium/Firefox 两种宽度实际下载。最终网页全站 885 passed、1 skipped。证据及边界见 `docs/account-export.md` 和 `docs/worklog/l184/account-export-results.md`。

### A2 导出通知及本人研究审校（L184-CI/CJ，2026-11-30）
- 导出通知复用收件箱权限过滤，撤楼、屏蔽和旧通知去重不因下载失效；配置内部研究审校库且当前具备资格时，导出本人规范问题与题卡意见并保留来源／版本，其他人意见不导出。未配置或无资格明确提示遗漏；配置了库但读取失败则拒绝整个导出。两库读取不保证同一时点，返回前重核会话和资格。
- 通知及权限专项 61 passed；审校、通知和导出专项 46 passed；包含 CJ 的网页全站 899 passed、1 skipped。最终代码在真实问题私有副本用两个测试账号实测，读者没有审校意见、审校者只得到自己的意见，Chromium/Firefox 两种宽度完成下载。附件字节、历史版本及其他存储面仍未包含，不能视为完整导出。后续 CL 的全站结果另记。

### A0 独立工程公开边界核对（L184-CG，2026-11-30）
- 只读检查 `ai_math_recommend@dd659092d3f9a6542da1445ac812bf6ec0d0c514`：`apps/api` 启动仍调用 `create_all`，README 明示没有迁移框架；`apps/web` 未检出 MathJax/KaTeX 引入。PostgreSQL URL 配置不能替代集成测试，未找到 OIDC 集成证据。
- 使用 `docs/tuesday-demo/ai-math-boundary-probe.py`、系统 Python 及全新临时 SQLite，不修改金标准和原工程数据：匿名导入 30 张金标准、读取 `scored` 卡、抽卡及自填 `human:` 审校人写意见均返回 200。源接口是原型，未通过原方案 A0 公共访问和可信审核身份条件，不能对外开放。已将四项单列在 `docs/tuesday-demo/acceptance.md`。

### A2 注销后的存储面核对（L184-CK，2026-11-30）
- 从 L184-CG 已恢复四库再次复制到新临时目录，仅注销副本中的测试审校账号：会话及待上传附件清除，旧账号不可再登录，另一测试账号仍可登录；其 2 条帖子、1 条独立研究审校意见、邮箱和密码摘要仍在。未注销活动演示账号，也未更改研究源库。
- 既有界面说明公开帖子保留，当前注销实现不能称为所有个人数据或备份已物理删除。收藏、浏览器草稿、正式附件、保留时限与备份处理仍需单独核对并明确策略。脚本 `docs/tuesday-demo/closure-audit.py`，数据目录在系统临时目录，不包含真实用户。

### A2 注销验证令牌与旧账号（L184-CL，2026-11-30）
- 独立恢复副本中发现注销后邮箱验证令牌仍留存。注销事务现在删除该账号全部邮箱令牌；旧库中已注销账号的残留验证令牌无法再使用，重复注销时也会清理，其他账号令牌不受影响。合成数据库先重现缺陷；测试还用数据库触发器验证清理失败时整笔注销、会话与回执回滚。
- 账号、导出、CSRF 和登录相关专项 47 passed；包含 CL 的网页全站 905 passed、1 skipped。最终隔离四库副本再验：会话、验证令牌及待上传附件清除，另一个账号可登录；原账号邮箱、密码摘要、收藏、头像字节、2 条帖子和 1 条独立审校意见仍保留，头像公开访问返回 404。保留策略与备份处置仍待明确；不是完整个人数据删除。

### A1 首批真实问题候选来源盘点（L184-CN，2026-11-30）
- 在 v53 私有备份只读选取 5 条实际问题，逐条确认规范编号、代表卡、原文哈希与阅读稿修订关联；该备份中 5 稿均待审且无师生意见。官方 arXiv 论文页面及许可链接已核对：4 条显示授予 arXiv 的非独占分发许可，1 条显示 CC BY 4.0。论文许可不自动覆盖本站数据库、机器稿及第三方材料。
- 多篇论文摘要报告相关问题的结果，必须对照各卡具体范围和最新进展，不能简单沿用原研究库 `open` 标签。候选、固定论文版本、许可链接及待审事项见 `docs/tuesday-demo/seed-candidates.md`；没有将任何候选发布、认定为人工批准或更改源数据。
### A2 治理链路隔离复验（L184-CP，2026-11-30，部分完成）
- 从私有演示恢复点复制四库到新临时目录，仅在副本增加合成的第二名站务；不修改活动演示库或 L188 数据。对真实问题关联的演示主题发起合成举报，站务处理后由本人申诉。
- 原处理人复核返回 403；撤销第二站务角色后，其既有会话复核也返回 403；重新授予角色后可独立撤销处理。核对本人私有结果、限制解除、公开资料不泄露复核理由及重复请求幂等。`uv run --locked python docs/tuesday-demo/governance-check.py` 通过，采用 TestClient 而非浏览器；真实身份、其他撤权路径与完整设备验收尚未完成。

### A2 当前站内头像导出（L184-CO，2026-11-30，部分完成）
- 导出当前会话账号的已处理 PNG、版本和媒体类型；未设置时为 null，不包含未保存的头像原始上传文件。Base64 字符及记录数计入既有上限；其他账号头像不得导出。
- 导出、头像及注销令牌专项 34 passed；私有 HTTPS 副本两账号导出通过。包含 CO 的全站运行结果为 910 passed、2 failed、1 skipped；失败的 `test_research_card_review_l188.py::test_card_review_web_permission_version_and_draft_retention` 与 `test_research_metadata_l188.py::test_internal_page_displays_metadata_only_for_matching_source` 随后单独重跑 2 passed。运行期间 L188 共享文件在并行修改，失败原因未确认；不能将该轮视为全站通过。此前 CL 的 905 passed 只覆盖当时版本。其余导出缺口及真实设备待验，未部署。

### A0 原型工程基线复验（L184-CR，2026-11-30，部分完成）
- 独立仓库 `ai_math_recommend@dd659092d3f9a6542da1445ac812bf6ec0d0c514`：`python -X utf8 scripts/validate_gold_set.py` 30/30 通过；禁用第三方 pytest 自动插件及缓存后 `python -m pytest -q -p no:cacheprovider` 为 161 passed。执行后 `git status --short` 为空；不修改金标准、现存数据库或原型源码。
- 这是原工程既有基线，不等于公开边界通过。此前独立临时库实测该原型匿名请求可读取 `scored` 卡和自填 `human:` 审校身份，A0 仍需真实身份、授权和发布版本投影，详见 `docs/tuesday-demo/acceptance.md`。

### A2 导出前身份复核（L184-CQ，2026-11-30，部分完成）
- 导出表单要求当前账号密码；复用持久化限流，在独立的 15 分钟固定窗口内按账号及全站限制尝试，既有 CSRF、换号与撤权检查保持生效。读取期间密码摘要变化时拒绝返回，口令不写入响应。此做法覆盖本机现有密码账号，不能代替方案中的 OIDC 身份接入。
- 导出、头像、注销令牌和登录表单专项 49 passed；错误或缺失密码、限流、他人账号、CSRF、换号、撤权、读取中改密均有测试。私有 HTTPS 演示双账号导出通过；隔离合成库 Chrome 158 / Firefox 159 的 1100×844 与 390×844 实际填写并下载通过，截图及脚本见 `docs/worklog/l184/account-export-results.md`。最终网页全站 919 passed、1 skipped、1 条既有 Starlette/httpx 弃用提示，454.37 秒；共享工作区存在并行车道，之前 2 项失败及单独重跑通过仍保留于 CO 回执。真实设备和完整数据范围仍待验，未部署。

### A1 英文检索核对（L184-CS，2026-11-30，部分完成）
- 在 v53 私有全量副本通过本机 HTTPS 用测试账号检索真实候选，编号 `op-2026-001622`、标题词 `Unirationality` 及全大写、另一候选的 `Talagrand`、第三候选的 `wave kinetic` 均在首页找到相应编号；分别返回 1、9、9、13、6 条首页结果。`docs/tuesday-demo/search-check.py` 保留精确样例和断言。
- 验证的是英文标题词匹配，不代表任意英文同义别名均可命中；先前中文“多气泡”仍无结果。样例均是内部候选，未据此判断数学状态或公开资格。

### A0 原型初始迁移试验（L184-CT，2026-11-30，部分完成）
- 在独立 Git 仓库 `ai_math_recommend@dd659092` 的未提交工作中新建实验性 Alembic 初始迁移、Python 3.13 固定依赖及 ADR-015；仅映射既有 cards/card_versions，不改变原始字段、状态机、发布门禁或应用启动。要求显式数据库 URL；无版本旧库、空版本表、缺失基线表均拒绝，禁止会删除历史的初始降级。
- 新建临时 SQLite 的迁移结构与 ORM 比对无差异，重跑幂等；现有 API 可在新库导入 30 张金标准卡并保持 `scored`、发布门禁未通过。专项 6 passed，整个原型测试 167 passed，金标准文件结构校验 30/30；仅使用临时隔离库与独立工具环境。初次试验发现结构检查开启隐式事务导致版本号未提交，修正后重新测试通过。
- 真实 PostgreSQL、既有数据库接入、备份恢复、故障回退和并发迁移未验；应用仍 `create_all`，不宣称完成 A0 迁移，也不应将初始迁移或手工 stamp 用于旧库。详见 `ai_math_recommend/docs/adr/ADR-015-experimental-alembic-baseline.md`；工作保留在该仓库未提交。

### W7 私有演示恢复点更新（L184-CU，2026-11-30，部分完成）
- 暂停 L184-CG 专用回环服务，使用既有 `research_backup_l188.backup/verify` 创建全新 `demo-backup-v2` 并复制到 `demo-restore-v2`，两者通过四文件 SHA-256、SQLite 完整性、架构和问题／题卡来源哈希绑定检查。旧备份、L188 正式数据及服务不受影响。
- 将恢复点再次复制至独立探针副本，使用应用/TestClient 核对问题、测试审校意见、关联主题以及后续第 3、4 楼引用原楼。恢复库单独只读核对 2,462 张未归并；该数量断言随后补入脚本，其余备份／恢复流程已完整运行。专用演示服务已重启，双测试账号 HTTPS 导出通过。
- 四库分别顺序快照，不是跨库原子事务；本次只暂停了单机专用服务，不代表多人环境停写或生产 RPO/RTO 达标。备份不含单独的本机凭据文件；复制、保管及后续恢复须按正式策略处理。

### A0 PostgreSQL 本机隔离联验（L184-CV，2026-11-30，部分完成）
- Windows 本机未发现现成数据库命令或服务。使用 PostgreSQL 官方下载页所指向 EDB 的便携 PostgreSQL 17.12-2，包 SHA-256 `520c8c6f19abb3b31fa83ec5e486e2f769eedd7593d94e60a7cda8a5bfb4df91` 与发布方校验文件一致；仅在独立目录使用服务器必要文件。中文目录下初始化遇到 UTF-8 路径错误，换到新建的 `D:/l184-postgresql-isolated-v1` 后成功。无系统服务，测试实例只绑定 `127.0.0.1:25432`、仅放合成数据，测试后正常停止。
- Python 3.13、Alembic 1.20.1、SQLAlchemy 2.0.48、Psycopg 3.3.9 的隔离环境下，`tests/unit/test_api_postgresql.py` 在两次全新实例上分别 2 passed；最终样例覆盖空库迁移与 ORM 比对、重复升级、30 张金标准导入及重复导入、缺少批准的发布拒绝、追加合成意见后原版本不变、破坏性降级拒绝及模拟旧库拒绝。`cluster_name`、主机、测试账号、库名及空库均先验检查。
- 这是单机合成实例，不代表真实旧库迁移、身份可信、生产 PostgreSQL 性能、并发或故障恢复通过。原型审核端点仍可自填人员身份，公开权限问题仍未解决；应用仍使用 `create_all`。测试依赖固定在 `apps/api/requirements-postgresql-test.txt`，来源和许可见 ADR-015。

### A0 PostgreSQL 合成备份恢复（L184-CW，2026-11-30，部分完成）
- 在新建的第三个本机 PostgreSQL 17.12 临时实例中建立四个空合成库，执行更新后的 `test_api_postgresql.py`，3 passed。备份用 `pg_dump --format=custom`，恢复用 `pg_restore --exit-on-error --no-owner --no-acl`，只对经实例标识、本机地址、用户名、库名和空库校验的合成库操作。
- 恢复前后 30 张题卡、31 条版本快照及 Alembic 版本的内容摘要一致；恢复库可通过原 API 追加第 32 条快照，发布门禁仍拒绝未批准卡，源库仍保持 31 条快照。测试身份是合成的，不能说明审核身份可信。测试结束专用实例停止，25432 无监听。
- 该演练覆盖单机合成数据，不代表正式备份、跨数据库一致性、生产 RPO/RTO、并发故障或真实旧库恢复验收。脚本、依赖版本及复现约束见 `ai_math_recommend/apps/api/README.md` 和 ADR-015。

### A1 多气泡检索线索（L184-CX，2026-11-30，部分完成）
- 只读查询 v53 静态备份：6 个规范编号的原始标题包含论文标题 `The Gaussian Double-Bubble and Multi-Bubble Conjectures`，分别为 `op-2026-006929`、`007509`、`008104`、`011027`、`012298`、`012610`（后五项省略共同的 `op-2026-` 前缀）。本机 HTTPS 的中文“多气泡”首页 0 条，英文 `multi-bubble` 首页 10 条，其中 4 条对应这 6 个编号；精确检查见 `docs/tuesday-demo/search-bubble-check.py`。
- 同一论文标题不代表这些卡片陈述完全相同，也不能据此判断猜想当前数学状态。未更改来源、别名或问题库代码；中文检索缺口及相关候选范围需后续处理。

### A0 OIDC 离线身份校验基础（L184-CY，2026-11-30，部分完成）
- 新增独立 `ai_math_recommend/apps/api/app/oidc_identity.py`：从调用方指定的受信 JWKS 选择唯一 `kid`、验证 RS256 签名和 RSA 强度，并检查 HTTPS issuer、受众/多受众 `azp`、时效、nonce 与 ASCII 主体；忽略令牌中的邮箱和角色，只输出 issuer/subject。拒绝 token 内指定密钥位置、重复密钥、弱密钥和非数字日期，错误不包含原令牌。
- 使用合成 RSA 密钥的 35 项离线安全测试通过；完整原型测试 202 passed、3 skipped（PostgreSQL 3 项无临时实例时按设计跳过，已在 L184-CW 单独通过）。固定依赖、协议出处及许可证见 `ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md`。
- 校验器未接任何路由，不抓取密钥、不处理授权码/PKCE、state 或会话，也不消费 nonce；同一 token 和 nonce 会重复验证成功，专项测试明确记录此限制。审核角色、撤权与真实提供商尚未实现，匿名候选读取及自填审核人问题仍存在，不能对外开放。

### A0 OIDC 一次性状态基础（L184-CZ，2026-11-30，部分完成）
- 新增独立状态表与 `0002_oidc_attempts` 迁移，不纳入旧 API 的 `create_all`。每次生成彼此独立的 32 字节随机 state、nonce 和浏览器绑定，只持久化分域 SHA-256 摘要；有效期 300 秒，需由未来调用方在令牌验证后与创建会话同一事务中原子消费。`LoginAttempt` 的文本表示不含随机值。
- SQLite 测试核对不同浏览器、错误 nonce、过期、向前时间边界、8 路并发单次成功、事务回滚、清理及恢复状态全部失效；签名校验和状态消费也用合成令牌组合检查。迁移测试验证单步回退只移除短期状态表、保留数学版本，直接退至 base 在更改前拒绝；缺少状态表的 head 版本拒绝启动迁移。
- PostgreSQL 17.12 第四个隔离实例 3 passed，含 8 路并发及备份恢复后的重放场景：备份后源库消费的旧状态，在恢复库通过显式全部失效后不能重放。实例已停止。最终原型全套 211 passed、3 skipped（3 项 PostgreSQL 已独立实跑）；30 张金标准结构校验通过。
- 状态表和校验器均未接实际登录。可信 JWKS 获取、授权码/PKCE、state/浏览器绑定、会话创建、角色、撤权及恢复后自动失效仍待实施；不能把基础模块当作 A0 完成或让原型公开。

### A2 注销清除当前头像（L184-DA，2026-11-30，部分完成）
- 在注销事务中把本人当前头像内容置空并推进版本；版本已达 SQLite 整数上限时保留该版本且仍允许注销。已注销账号以有效凭据重试时清理遗留头像，重复重试不会反复增加版本；其他账号头像不变。注销确认页明确提示当前头像清除与历史备份不会同步清除。
- 头像、账号导出、注销令牌和登录表单专项 51 passed；单独重跑最终确认文案及本人／他人头像断言 1 passed。故意触发令牌清理失败时，注销、头像、会话及凭据清理均回滚。恢复点的临时四库副本再次核对：本人当前头像、会话、邮箱令牌和待上传附件清除，另一个测试账号可登录；邮箱、密码摘要、收藏、2 条帖子及 1 条独立审校意见仍保留。
- 网页全站 935 passed、1 skipped、1 条既有 Starlette/httpx 弃用提示，492.19 秒。该轮开始后只调整了注销确认文案并增加其页面断言；最终文案和头像断言另行 1 passed，不把它误称为整轮覆盖最终文案。此项不删除历史备份、SQLite 空闲页/WAL、客户端缓存或其他存储面，不代表完整账号注销或物理删除；正式保留策略、真实设备及生产恢复仍待确定。演示服务已重启，两个账号 HTTPS 导出通过。

### A0 OIDC PKCE 状态绑定（L184-DB，2026-11-30，部分完成）
- 一次性尝试额外生成 64 字节随机 PKCE verifier，按 RFC 7636 生成 S256 challenge；只保存 challenge，不存 verifier。`check_attempt` 检查 state、nonce、浏览器绑定和 verifier，但不预留状态，最终仍须在已验证身份后与创建会话同一事务消费。状态、nonce、浏览器绑定和 verifier 均不出现在返回对象的文本表示中。
- `0003_oidc_pkce` 迁移对旧状态保留空 challenge，新代码拒绝使用；回退 PKCE 时先清空所有尝试，防止旧代码绕过绑定。直接退至 base 在任何清理前拒绝；SQLite 验证回退、数学历史、缺列拒绝、规范样例及 8 路并发。SQLite/OIDC/迁移专项 55 passed；第五个本机 PostgreSQL 实例专项 3 passed，覆盖并发、PKCE 回退及备份恢复，服务已停止。随后只补充公开的 `S256` 方法常量，完整原型测试 216 passed、3 skipped（PostgreSQL 测试在无实例时跳过）。
- 实际授权码交换、浏览器安全存放 verifier、issuer/redirect 绑定、provider 校验、会话和角色仍未接入；恢复备份后的强制失效也仍需接线。匿名候选访问及自填审核人问题未解决，不可公开。

### A0 OIDC issuer 与回调绑定（L184-DC，2026-11-30，部分完成）
- 一次性尝试增加可信 HTTPS issuer 和完整回调 URI 的分域摘要，并在预检查及原子消费时按原字符串精确匹配；拒绝无效 URL、明文 HTTP、用户信息、片段和编码控制字符。`0004_oidc_binding` 对旧尝试保留空绑定并使其不可用，回退时清理短期状态，直接退至 base 仍先拒绝。
- 离线令牌、状态和 SQLite 迁移专项 65 passed，覆盖错误 issuer/回调、旧状态、缺列、规范 PKCE、回退及并发；第六个本机 PostgreSQL 实例专项 3 passed，包含错误绑定、8 路消费、迁移回退和恢复，服务已停止。最终原型全套 226 passed、3 skipped（PostgreSQL 在无实例时跳过，已单独实跑）。
- 这是 RFC 9700 防混淆流程的一部分，不等于完整防护：实际回调仍需验证授权响应 issuer 或使用符合规范的独立回调，并将 issuer 关联受信授权/令牌/JWKS 端点。真实授权码交换、浏览器安全会话、角色和撤权尚未接入；原型现有匿名泄漏仍在，不可公开。

### W7 隔离审计临时副本清理（L184-DE，2026-11-30，部分完成）
- C 盘空间耗尽后，确认 `demo-restore-v1` 四库及清单完整，逐个解析并检查本会话 5 个注销审计、2 个治理审计临时目录均为本机临时目录中的普通目录且不含重解析点，然后只删除这些可重建副本；C 盘恢复约 1.8 GB。活动演示、v1/v2 备份与其他会话数据未删除；后续 uv 缓存转到 D 盘。
- 两个审计脚本改为运行后验证临时目录并清理。首次复测暴露 Windows SQLite 连接上下文不自动关闭句柄，导致临时文件清理失败；显式关闭所有连接后两脚本重跑均通过且报告副本已清理，首次失败留下的本车道残留也经路径核对后清理。持续空间管理仍需覆盖其他项目和长期备份策略。

### A0 私有演示候选内容权限矩阵（L184-DU，2026-11-30，未通过）
- 既有 v53 本机 HTTPS 进程使用游客、普通成员、审校与站务测试账号，检查问题页和 API、搜索、内部索引与审校页、相关题卡、来源、讨论和首页；输出仅保存状态、内容是否命中的布尔值与缓存头，不写出题目原文、阅读稿或凭据。登录只创建本轮测试会话，完成后注销并复核失效。[矩阵](docs/tuesday-demo/research-access-matrix.json)、[复测脚本](docs/tuesday-demo/research-access-matrix.py)。
- 结果：游客问题 API 401；普通成员问题 API 200 且含候选原文，问题页与内部审校页 200 且含待审阅读稿，搜索 API 200 且含候选标题。审校与站务相应入口可读，响应 `no-store`。该权限缺陷尚未修复；本次只核对一个候选及列出的入口，未命中标记不能证明其余内容安全，运行进程可能早于共享源码。

### A1 独立原型真实题卡阅读（L184-DT，2026-11-30，部分完成）
- 在隔离 SQLite 中由实际原型 API 导入 30 张金标准卡；使用合成服务器会话，Chrome 1100px/390px 从问题库检索 `OP-000001`，覆盖中文、英文别名、题号、领域、MathJax 公式、源码与待人工核验提示。原文件未修改、卡仍 `scored`，金标准结构检查 30/30；测试账号与请求头不是正式登录。
- 实际联验发现领域选择框永远为空、题卡状态容易被误认为已完成人工审校，以及撤权后的异步搜索异常；修复选择框和搜索请求顺序，突出内部参考与待核验状态，详情和列表请求失败显示提示并清除当前列表。窄屏公式增加左右方向键滚动及可见提示。角色撤销后新请求拒绝，不保证旧页面与已在途响应即时撤除。
- 浏览器专项 3 passed，原型全套 307 passed、4 skipped（PostgreSQL 另测）、3 条依赖弃用提示。[桌面截图](docs/tuesday-demo/web-math-real-1100.png)、[窄屏公式截图](docs/tuesday-demo/web-math-real-390-equation.png)、[浏览器联验](../ai_math_recommend/tests/unit/test_web_math_rendering.py)。真实来源许可、人工批准、真实身份、实体手机与正式公开均未通过；金标准不能充当已批准种子卡。

### A1 独立原型研究卡公式阅读（L184-DS，2026-11-30，部分完成）
- 修复 `ai_math_recommend/apps/web` 详情抽屉未定义题号的问题，在独立原型使用本地固定版本 MathJax 3.2.2 与 `ui/safe`。支持行内和块级公式、原始 LaTeX 展开、异常/加载失败源码回退和长公式局部横向滚动；金额中的单个美元符号保留。题卡展示涉及的 HTML 和证据链接作安全处理。
- Windows、Chrome 158.0.8127.37 无头使用合成题卡完成 1100px/390px 浏览器测试，覆盖数学表达、源码、危险链接、错误提示和组件加载失败；浏览器/API 专项 24 passed，原型全套 306 passed、4 skipped（PostgreSQL 另测）、1 条依赖弃用提示。[桌面](docs/tuesday-demo/web-math-1100.png)、[窄屏](docs/tuesday-demo/web-math-390.png)、[依赖来源与许可](../ai_math_recommend/apps/web/README.md)。第一次测试揭示 MathJax 会原样保留某些无效公式而不生成错误节点，补充对未处理分隔符的检测后重跑通过。
- 局限：未连真实身份、真实题卡和正式公开接口；未进行实体手机与正式依赖安全评估；本站和评论编辑器仍按原计划另行处理。

### A0/A1 原型公开快照抽取（L184-DR，2026-11-30，部分完成）
- 新增默认关闭的合成库实验抽取接口，仅在校验当前公开快照后按主领域均匀抽样，返回公开摘要；不读取草稿、内部评分或审核意见。抽样使用蓄水池，至多 50 项，不承诺返回顺序随机；它不等同于原内部推荐算法。
- 独立 PostgreSQL 17.12 v34 端到端专项 1 passed：覆盖空集合、两张公开卡、领域、数量边界、no-store、异常投影拒绝、草稿与下架隔离；实例已停止。SQLite/服务专项 9 passed，原型全套 304 passed、4 skipped（PostgreSQL 另测）、1 条依赖弃用提示。实验仍全量扫描，没有规模性能与限流验证；已开始的请求不能保证被撤下中断。真实 OIDC、来源许可、正式公开和浏览器接线仍未完成。

### A0/A1 原型受控发布接口与公开搜索（L184-DP/DQ，2026-11-30，部分完成）
- 独立 `ai_math_recommend` 原型接入默认关闭的 PostgreSQL 合成库实验接口：服务端管理员以所见审批版本发布或撤下，公开详情和搜索只读取完整性检查通过的已批准快照；旧发布接口仍返回 503。发布与撤下锁定当前会话和角色，公开指针存在时旧生命周期入口不能绕过撤下。
- 公开搜索支持题号、中文标题、英文别名、正文与主题、主领域及分页；草稿修改不改变已公开版本，待发布题卡和私有审校意见不参与匹配，撤下后新请求不再返回，损坏快照整次 503。实验采用逐条扫描，未完成全量规模性能测试、限流或已在途请求取消。
- 隔离 PostgreSQL 17.12 测试：v28 全组 4 passed；加入生命周期保护、严格请求体和搜索后，v33 端到端专项 1 passed，覆盖两张合成公开卡、分页、中英文检索、角色及会话撤销、审计失败回滚、草稿隔离、损坏拒绝和撤下。v32 首次检索断言因两张样本都含 Riemann 失败，改用唯一别名后 v33 通过；测试实例已停止。原型当前全套 303 passed、4 skipped（PostgreSQL 另测）、1 条依赖弃用提示。详细范围见 [原型说明](../ai_math_recommend/apps/api/README.md) 与 [ADR-017](../ai_math_recommend/docs/adr/ADR-017-experimental-version-bound-review.md)。
- 实验开关只允许隔离合成数据；真实 OIDC 和角色管理、对象权限、真实许可及人工核验、正式公开推荐、浏览器接线、数据库不可变权限、缓存失效、正式迁移和恢复均未完成。真实站点和真实题库未因此开放。

### A1/A2 原型撤下审计（L184-DO，2026-11-30，部分完成）
- 参考固定版本 CC98 [楼层管理组件](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/Topic/Topic-PostManagement.tsx) 的撤下理由与无权反馈；未复制第三方代码。
- 实现：PostgreSQL 实验函数要求当前管理员、所见公开审批版本和 1–500 字理由；在同一事务删除当前指针并追加操作者、理由、时间及修订关联。旧版本不能撤下新指针，无指针的重复请求返回 false。实验迁移 `0010_public_withdrawals` 创建审计表、理由长度约束与修订外键，非空历史禁止危险回退。
- 验证：SQLite 迁移与服务专项 31 passed；PostgreSQL 合成库全组 3 passed，补充管理员撤权及理由不进入公开投影断言后专项另 1 passed，实例均已停止。覆盖两路并发只产生一条、权限撤销、旧版本和非法理由拒绝、写失败回滚、恢复后审计保留。原型全套 300 passed、3 skipped、1 条既有弃用提示；金标准结构 30/30。
- 边界：功能仍未接真实身份或公开 API；审计及修订表尚无数据库不可变权限，恢复批量停用缺逐项审计，理由可见范围、通知、缓存和真实版权核验仍待完成。SQLite 仅验证迁移结构，发布与撤下继续拒绝。

### A1 原型公开读取与撤下实验（L184-DN，2026-11-30，部分完成）
- 实现：仅供 PostgreSQL 内部实验的读取函数通过指针和现存问题定位公开修订，重新检查规范 JSON、摘要和字段白名单；管理员撤下在调用方事务中锁定问题、当前角色和指针后删除指针，保留历史，重复撤下返回 false。SQLite 继续拒绝。
- 验证：PostgreSQL 17.12 合成库专项 1 passed，含无权撤下、删除失败回滚、撤下后不可读、异常摘要和额外私有字段拒绝、旧备份指针停用及历史保留，实例已停止。原型全套 296 passed、3 skipped、1 条既有弃用提示；PostgreSQL 另测。
- 边界：摘要不是防有数据库写权限者同时修改的签名；撤下尚无理由、审计、通知或公开缓存处理，修订也未获得数据库不可变保护。没有真实发布、匿名路由、内容版权核定和正式恢复，不能上线。

### A0 原型公开修订实验迁移（L184-DM，2026-11-30，部分完成）
- 实现：实验迁移 `0009_public_revisions` 建立公开修订及指针、复合外键；head 版本缺表、缺列、缺指针外键或缺唯一版本索引时拒绝继续。降级先检查公开数据及下层历史/授权数据，避免 SQLite 多步 DDL 部分回退。
- 验证：合成 SQLite 检查升级、模型匹配、缺表/缺外键拒绝、公开修订保留和空库回退；PostgreSQL 合成实例最终 3 passed，包含无效指针外键拒绝、并发发布及备份恢复，实例已停止。首轮测试因新保护优先报告公开指针而旧断言仍期待审校绑定而失败，调整预期后完整重跑通过。原型全套 296 passed、3 skipped、1 条既有弃用提示。
- 边界：只用于新建合成库；SQLite 仅验证外键结构，应用未启用 SQLite 发布或外键策略。真实旧库采用、不可变数据库权限、发布入口、撤下和公开读取仍未完成。

### A0 原型跨标签换号验证（L184-EY，2026-11-30，部分完成）
- Chrome 两标签切换不同合成账号时复现旧响应早于定期核验的时序问题；内部读取显示前新增会话核验，禁用两种通知并放行旧响应后不重现，浏览器与身份专项 **8 passed / 1 skipped**。增加请求量且网络核验后仍有短暂并发窗口；真实账号、缓存和其他设备待验。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 原型双通知不可用回退（L184-EX，2026-11-30，部分完成）
- 两个跨标签通知通道均不可用时定期核验会话，检测退出或会话变化并清理内部内容；Chrome 合成测试验证跨标签退出及旧响应，身份与网页专项 **8 passed / 1 skipped**。真实换号、后台节流、代理和其他设备待验。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 原型跨标签通知回退（L184-EW，2026-11-30，部分完成）
- 原型同时使用无身份信息的 BroadcastChannel 和 localStorage 通知；Chrome 合成测试分别禁用其中一种，跨标签退出、旧详情和延迟响应清除均通过，相关专项 **5 passed / 1 skipped**。两种同时不可用、真实换号和其他设备待验。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 原型跨标签内容清理（L184-EV，2026-11-30，部分完成）
- 原型网页失焦／隐藏清除内部列表和详情，旧请求返回不再写入；同源标签发送无身份信息的变更通知并重新核权。Chrome 在隔离环境验证另一标签退出后，旧详情及已成功但延迟返回的列表不再显示；相关专项 **3 passed / 1 skipped**。真实换号、存储禁用、其他浏览器及设备待验。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 原型登录界面实验（L184-EU，2026-11-30，部分完成）
- 原型网页在实验身份路由可用时提供登录、退出入口，退出成功刷新；Chrome 合成身份验证同标签登录、题卡读取和退出后列表清除，浏览器专项 **3 passed / 1 skipped**。跨标签换号、旧详情和在途请求清理尚未完成，不用于真实数据。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 顺序换号会话撤销（L184-ET，2026-11-30，部分完成）
- 实验回调在创建新会话的同一事务撤销浏览器原有会话；两个合成账号顺序换号、失败重放和新旧凭据状态通过，相关专项 **10 passed**。并发回调、跨设备会话和真实账号仍待完成。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 多标签状态隔离（L184-ES，2026-11-30，部分完成）
- 实验登录按 state 分开短期 Cookie；模拟两次尝试逆序完成并拒绝重放，浏览器已有 5 次未完成尝试时拒绝继续，相关专项 **5 passed**。该上限不是并发原子限流，旧会话撤销和真实多标签浏览器仍待验证。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 主应用模拟联验（L184-ER，2026-11-30，部分完成）
- 在独立子进程启动实际原型应用，使用新临时 SQLite 迁移和模拟 IdP 验证登录、内部题卡角色授予与撤权、跨站写入拒绝及退出；相关专项 **6 passed**。测试客户端不是实际浏览器，真实 IdP、人员授权和对象权限未完成。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 原型启动配置（L184-EQ，2026-11-30，部分完成）
- 原型以显式实验开关加载身份路由与 Cookie 角色检查；默认关闭，缺少可信配置或密钥无效时启动失败。原型全量 **320 passed / 8 skipped**，其后新增主应用导入测试的配置组另 **2 passed**；真实 IdP、多标签、限流和正式部署未完成。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 原型问题接口联验（L184-EP，2026-11-30，部分完成）
- 隔离应用挂载原型实际问题路由；模拟登录无角色时拒绝，赋审校角色后读合成内部题卡，撤权后拒绝；真实 Chrome 两种回环站点及 API 专项 **6 passed**。主应用未接入，真实身份与逐对象权限待完成。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC Cookie 角色授权实验（L184-EO，2026-11-30，部分完成）
- 默认关闭的原型 Cookie 路径复用服务器角色，模拟登录后验证普通身份拒绝、审校角色通过、管理员权限隔离、撤权和跨站写请求拒绝；身份和浏览器专项 **56 passed**。主应用未开启、真实 IdP 和对象级权限未完成。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 跨站模拟验证（L184-EN，2026-11-30，部分完成）
- Chrome 通过 `localhost` 模拟授权页返回 `127.0.0.1` 应用，验证 Lax 状态 Cookie、回调、重放拒绝和退出；同站情况重测，身份专项 **53 passed**。同进程模拟不代表真实 IdP、代理或移动浏览器联调。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC Chromium 隔离验证（L184-EM，2026-11-30，部分完成）
- 在独立回环 HTTPS 与临时 SQLite 上用 Chrome 无头验证实验登录、Cookie、回调重放和退出，身份专项 **52 passed**。模拟授权页与应用同站，不证明跨站 IdP 和真实身份；主应用未接入。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 浏览器回调实验（L184-EL，2026-11-30，部分完成）
- 增加未接入主应用的独立实验路由，在 HTTPS 测试客户端和模拟身份提供方上完成状态 Cookie、回调、会话和退出；错误 state、重放及跨站退出被拒，身份专项 **51 passed**。不是实际浏览器、真实登录或现有 API 授权验收。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 浏览器状态基础（L184-EK，2026-11-30，部分完成）
- 独立原型用认证加密封装短期浏览器状态，回调解封后核对 state 与数据库绑定；篡改、错误密钥、跨回调、过期及消费后重放被拒，相关专项 **50 passed**。安全 Cookie、密钥治理、多标签和真实登录仍未接入。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 授权请求基础（L184-EJ，2026-11-30，部分完成）
- 原型按服务器配置构造 `openid` 与 S256 授权跳转，检查已绑定状态、issuer、回调和浏览器秘密；跳转地址不包含 verifier 或浏览器绑定密钥，相关专项 **49 passed**。真实身份提供商、受保护浏览器状态和登录页面未接入。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 并发回调检查（L184-EI，2026-11-30，部分完成）
- 在公钥请求前拒绝格式无效令牌；模拟提供商配合临时 SQLite 强制四路并发回调，最终只提交一个会话。相关专项 **48 passed**；失败方可能为数据库并发错误，真实提供商、PostgreSQL 和浏览器错误处理未验证。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 交换与会话联接（L184-EH，2026-11-30，部分完成）
- 在独立原型串联授权码交换、可信公钥获取、令牌验证和事务内一次性会话；模拟提供商验证有效签名、错误签名、回滚和重放，相关专项 **47 passed**。调用方必须提交后才能使用凭据；真实浏览器、提供商和并发运行策略未接入。[ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)

### A0 OIDC 授权码交换基础（L184-EG，2026-11-30，部分完成）
- 原型新增公有客户端授权码交换，网络请求前校验 issuer、状态、浏览器绑定和 PKCE；模拟提供商拒绝重定向、重复字段与超大响应。交换、状态和密钥专项 **41 passed**；令牌仍需验证并原子消费状态，真实登录和提供商未接入。详见 [ADR-016](../ai_math_recommend/docs/adr/ADR-016-oidc-token-verification-prototype.md)。

### A2 治理浏览器联验（L184-EF，2026-11-30，部分完成）
- 实验：使用已校验 v53 的新四库副本、合成账号和独立 HTTPS，桌面与 390px 浏览器均完成举报、站务限制、本人申诉、原处理人回避、另一站务复核撤销及本人结果查看；撤权后站务页面 403，非本人回执 404，公开资料不显示私人理由。
- 证据：[步骤、结果和截图](docs/tuesday-demo/governance-browser-record.md)。首轮测试误用禁用判断而失败，改为检查按钮后在新副本两视口通过；独立服务已停止。实体设备、真实身份、在途撤权和正式治理政策仍待验。

### A0 原型运行身份隔离（L184-EE，2026-11-30，部分完成）
- 实现：默认关闭的实验发布路由检查登录身份、当前身份及成员角色，拒绝对象／数据库／schema 所有者以及超级用户等特权身份；迁移路径仍可使用所有者。独立只读账号保持无内部审核表读写权限。
- 验证：隔离 PostgreSQL 中直接所有者、超级用户 SET ROLE、各项特权、NOINHERIT 特权成员、schema 创建权均被拒；只读角色专项 **1 passed**，发布流程与 Chrome 桌面／窄屏专项 **2 passed**，原型最终全量 **311 passed / 8 skipped**。实例已停止。详见 [身份隔离记录](docs/tuesday-demo/role-isolation-record.md)。
- 边界：可信所有者仍能替换函数并绕过，测试写入角色权限较宽；正式身份、精确角色权限、真实部署和恢复未完成，实验保持关闭。

### A0 原型只读身份保护实验（L184-ED，2026-11-30，部分完成）
- 实现：实验迁移 `0012_guard_lock_helper` 将固定历史表的锁能力收窄为默认不开放的无参数函数；公开路由调用前后校验定义和权限，并在事务内校验触发器。只读登录角色无审核表读取、写入或维护权限也可读取公开快照。
- 验证：PostgreSQL 17.12 新建合成库中的角色、误授权、伪造函数、并发锁、保留／丢弃 ACL 恢复和降级检查 **2 passed**；既有 PostgreSQL 发布、迁移和备份专项 **3 passed**；原型全量 **311 passed / 8 skipped**，金标准 **30/30**。隔离实例已停止。详见 [只读权限实验](docs/tuesday-demo/readonly-guard-record.md)。
- 边界：本阶段当时未强制运行身份与所有者分离，后续 L184-EE 增加运行身份检查；所有者和超级用户仍可绕过。真实数据库、角色配置、跨集群恢复和正式部署未验证，实验保持默认关闭。

### A0 原型原子发布快照实验（L184-DL，2026-11-30，部分完成）
- 实现：独立 PostgreSQL 实验函数在调用方事务内重新核验版本批准并锁定服务器管理员角色，追加发布版本、公开字段修订和指针；SQLite 明确拒绝。恢复实验在同一事务撤销会话、登录状态及角色并清除公开指针，保留修订，防止旧备份复活已下架内容。
- 验证：合成 PostgreSQL 全组先 3 passed；最终发布/恢复专项另 1 passed，覆盖两路并发仅一次成功、重复提交和改稿后旧批准被拒、非管理员拒绝、修订或指针写失败回滚、草稿修改不改变已存投影、恢复失效与恢复失败回滚；实例已停止。原型全套 293 passed、3 skipped、1 条既有弃用提示；此后只对 PostgreSQL 专项补充旧批准拒绝断言并单独通过。
- 边界：实验表只由测试显式创建，尚无正式迁移、API/匿名读取、真实身份、下架及恢复重授权流程；重复提交目前拒绝而非幂等成功。修订只在函数内按追加方式写入，数据库尚未强制不可变。版权和数学正确性未核验，不能上线。

### A0 原型公开字段投影（L184-DK，2026-11-30，部分完成）
- 实现：纯函数只投影题号、指定被审版本、标题、陈述、分类、来源及标明核验状态的证据；通过嵌套白名单排除内部审校、模型记录、未知字段和证据备注，并过滤危险协议、带凭据或非法端口的链接。非公开范围或缺失必要身份拒绝投影。
- 验证：合成数据检查嵌套字段隔离、输入不可变、版本和范围校验及危险 URL；原型全套 292 passed、3 skipped、1 条既有弃用提示。全套开始后收紧空用户名 URL 处理并单独重跑投影专项 7 passed，不将其误记为全套覆盖该最后一行。
- 边界：输出只是 JSON，客户端仍需安全呈现文本；允许的 HTTP(S) 不代表链接可信、版权可用或数学结论正确。字段范围仍需业务审定，函数未连接发布、身份核验或匿名读取，不能直接公开。

### A0 原型发布前审校核验（L184-DJ，2026-11-30，部分完成）
- 实现：新增未接入发布接口的事务内校验，核对当前稿、原稿及审校后快照的摘要和结构变化、最新批准、当前服务器角色、Schema、显式公开范围及原有数学门禁。先刷新事务内待处理改动；旧批准、审校人撤权、内容或历史变化、内部稿以及门禁失败均不能通过。原 `/gate` 在发布未启用期间明确返回不可发布，避免误报。
- 验证：校验与 API 专项 30 passed，覆盖同事务撤权和伪造一致摘要后的未审内容修改；PostgreSQL 17.12 隔离实例 3 passed，验证审校人角色锁会阻止并发撤权，实例已停止。原型全套 285 passed、3 skipped，1 条既有弃用提示。
- 边界：校验结果必须在同一事务内使用，SQLite 还需要专门的写锁策略；`visibility=public` 不证明数学正确性或版权。发布、公开快照、真实角色授权及正式恢复均未完成，不能公开。

### A0 原型版本唯一与并发保护（L184-DI，2026-11-30，部分完成）
- 实现：旧 ORM 更新带版本条件，过期写入回滚并返回 409；新迁移建立 `(problem_id, version)` 唯一索引，遇到重复历史先停止而不删除数据。有历史、角色、会话或审校绑定时保守拒绝可能削弱保护的降级。启动和迁移均拒绝缺失或仅覆盖部分行的同名索引。
- 验证：隔离 SQLite 中复现旧写入覆盖和重复版本，再验证修复、与审校交错、历史重复迁移拒绝、回滚及缺失/部分索引拒绝；PostgreSQL 17.12 合成库 3 passed，含陈旧 ORM 写入、审校并发、部分索引拒绝与备份恢复，实例已停止。原型全套 277 passed、3 skipped（PostgreSQL 另测）、1 条既有弃用提示；全量开始后只调整了说明文案。
- 边界：未对真实旧库及外部写入执行检查；ORM 保护不能约束绕过应用的直接 SQL。停机迁移、旧数据对账、正式恢复和发布事务仍未完成，发布保持关闭。详见 ADR-015/017。

### A0 原型审校版本绑定（L184-DH，2026-11-30，部分完成）
- 实现：审校请求须提交审校人实际阅读的 `expected_version`；服务端核对当前卡和唯一旧快照，再对版本和完整快照执行条件更新，同一事务写入服务端审校身份、决定、旧/新快照摘要与新版本。缺少版本返回 422，过期或历史不一致返回 409；不得将客户端兼容字段当作身份。
- 验证：隔离 SQLite/API 专项 48 passed，覆盖伪造审校人、快照不一致及重复、两路并发和插入失败回滚；PostgreSQL 17.12 合成数据专项 3 passed，覆盖两路并发、迁移保护、认证及含绑定的备份恢复，服务已停止。原型全套 268 passed、3 skipped（PostgreSQL 另测）、1 条既有弃用提示。
- 边界：摘要不是数字签名；旧写路径尚未统一并发控制，版本表也没有唯一约束。历史审校不会自动获得可信绑定；发布仍关闭，只有在全写路径、发布事务、公开快照与真实权限联验后才能考虑恢复。详见 `ai_math_recommend/docs/adr/ADR-017-experimental-version-bound-review.md`。

### A0 原型默认拒绝与审校身份（L184-DG，2026-11-30，部分完成）
- 参考：核对固定版本 CC98 [登录组件](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/LogOn.tsx) 的输入、状态与失败反馈，以及 [楼层管理组件](https://github.com/ZJU-CC98/Forum/blob/d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/Topic/Topic-PostManagement.tsx) 的无权限反馈；该仓库是前端，不以其界面判断代替服务端授权，也未复制其登录代码。
- 实现：`ai_math_recommend` 研究 API 默认验证服务端会话及角色，匿名 401、无角色 403、身份表不可用 503，响应 `no-store`；审校人由会话与服务器角色确定，客户端字段不决定身份。管理员操作与审校操作分开，撤销角色或会话后下一请求失效。`0006_oidc_role_grants` 防止含角色或会话记录的破坏性降级。
- 安全回退：旧审校没有绑定具体内容版本，`/publish` 暂时一律 503，直到可信版本绑定与公开快照实现。旧备份可能复活已撤销角色，恢复处理必须停访问，并在一个事务撤销会话、清理状态及角色；后续可信授权流程尚未实现，不得当作生产恢复步骤已接入。
- 验证：合成 SQLite 专项及 API 测试 42 passed；PostgreSQL 17.12 独立合成库 3 passed，含真实 API 认证、恢复前后访问、角色/会话失效与降级保护，实例已停止。原型全套 262 passed、3 skipped（PostgreSQL 另测）、1 条既有弃用提示；此后仅补充恢复失败回滚断言和说明，相关 8 项再次通过。旧库、真实身份、人员授权、对象权限、真实网络和发布功能均未验收。

### A0 OIDC 服务端会话基础（L184-DF，2026-11-30，部分完成）
- 交付：隔离原型新增只保存随机凭据摘要的服务端会话及 `0005_oidc_sessions` 迁移。令牌验证、一次性状态消费和创建会话由调用方在同一事务中执行；可检查过期、撤销，并在恢复后统一撤销会话和清理状态。旧 API 不会自动创建新表，也未接入新会话。
- 验证：SQLite 迁移与会话专项 20 passed，覆盖错误凭据、8 路并发、回滚、失效和降级保护；PostgreSQL 17.12 本机合成库 3 passed，包含 8 路并发仅创建一个会话、非空会话表拒绝降级以及 `pg_dump`/`pg_restore` 后失效。Windows 测试启动时两次因等待服务进程而停掉独立实例，随后修正执行方式并通过；最终实例已停止。
- 原型全套 257 passed、3 skipped，1 条既有弃用提示；3 项 PostgreSQL 在独立实例另行实测。未使用真实账号、提供商或现有数据库。真实授权码交换、浏览器绑定和 cookie、响应 issuer、角色、撤权、恢复自动接线及权限隔离仍未完成；当前原型不能公开。技术细节和风险见 ADR-015/016。

### A0 OIDC 可信密钥获取基础（L184-DD，2026-11-30，部分完成）
- 新增仅供内部调用的 JWKS 获取：只使用服务器预配置 HTTPS 地址，不接受令牌中的密钥 URL；禁用重定向和环境代理继承，限制 64 KiB / 128 把公钥、响应类型和流读取时间，拒绝压缩、重复 JSON 字段、私钥及对称密钥。错误令牌头在网络请求前拒绝；提供商故障与令牌无效使用不同的通用错误，不包含令牌或配置 URL。每次重新获取，尚无缓存和真实提供商联验。
- 模拟 HTTP 检查正常密钥及轮换、错误签名、恶意头、重定向、错误类型、压缩、超大/嵌套响应、超时和慢流。测试发现固定 chunk 大小会让慢流在累计到缓冲区前绕过逐块截止检查，改为逐原始块检查；同时在密码库解析前限制 RSA 参数长度。OIDC 三组专项 76 passed，原型全套 250 passed、3 skipped，1 条既有 Starlette/anyio 弃用提示；PostgreSQL 测试在无实例时跳过，见 L184-DC 的独立实测。
- 该函数尚未接入 API 登录，issuer 与 JWKS 的对应关系依赖可信服务端配置，实际部署仍需网络出口控制、受限并发、限流、缓存/轮换策略、真实 TLS/DNS 和提供商联验。HTTP 超时与逐块截止不是所有 DNS/网络行为的硬实时保证；现有匿名访问及冒名审校问题仍未解决。



### A0 内部研究页换号保护（L184-FE，2026-11-30，部分完成）
- 实验角色保护扩展至内部问题索引、审校队列与详情、卡片列表与详情，核验当前账号、角色及目标存在性；换号隐藏旧页面，切回原账号时保留未提交的审校意见。未修改评论编辑器或 L188 页面。
- v53 隔离副本、合成身份和 Chrome 1100/390px 验证普通成员及另一审校账号换号、原账号恢复和离线遮盖；候选核权响应延迟复测通过，专项 42 passed。活动演示未更新，内容仍在 DOM，核验间竞态、真实身份、实体设备和固定版本全量回归待完成。详见 `docs/tuesday-demo/research-page-guard-record.md`。

### W7 固定快照和受限演示准备（L184-FF/FG，进行中）
- 共享网页源码、测试和依赖文件已逐文件核对后复制到 `_scratch/l184-web-frozen-v1`；完整回归正在副本运行，日志为 `pytest.log`，完成后检查 `result.json` 和测试前后散列。原公开样例文件和副本散列一致；此时不能记为回归通过。
- 另写独立演示准备／启停脚本：只有完整回归成功且快照散列未变才允许准备，未完成、失败、已改动及成功四种门槛用临时夹具验证；PowerShell 脚本通过语法解析。新演示尚未创建、启动或实测，现有服务和数据未修改。
- 已准备角色 API 与双视口换号浏览器检查脚本，仅通过语法检查，须待回归结束及新演示启动后实际执行；不视为演示验收通过。
- FF 固定快照完整回归结果 **1099 passed、1 skipped、1 failed**，快照文件测试前后散列一致。失败为 `test_current_environment_imports_current_release`：测试在 `-I` 隔离模式下检查环境绑定，复用的原虚拟环境指向原工作区，未指向快照，测试正确拒绝；这是回归环境配置缺陷，不算通过。日志与结果位于 `_scratch/l184-web-frozen-v1/`。同时 FH 发现快照含列表换号缺陷，修复后需以绑定新快照的独立环境重跑。

### A0 问题列表及搜索换号核验（L184-FH，缺陷待修）
- 在 v53 隔离副本、合成身份和 Chrome 1100/390px 下，审校者打开 `/problems` 和问题搜索，另一标签换成普通成员后，两个旧页面仍显示候选链接；普通成员直接请求候选详情返回 404。见 `docs/tuesday-demo/cross-tab-v24-result.json`。v23 因测试选择器不适用于搜索结果的绝对 URL 中止，并非产品验收结果。
- 因此 FF 快照即使全量通过也含此已知缺陷，不能视为新演示的完整安全基线；现有活动服务未改变。FI 跟进修复和复测。

### A0 问题列表及搜索换号保护（L184-FI，部分完成）
- 已对实验角色保护下由审校者打开的列表和搜索页面增加会话重核，换号时隐藏旧候选、搜索输入和身份栏；普通成员自己打开的列表和搜索不受此显示保护影响。v53 隔离副本 Chrome 双视口覆盖这两页及此前候选、内部索引、审校、卡片、未提交意见和离线场景，见 `docs/tuesday-demo/cross-tab-v26-result.json`；角色、搜索和研究页专项 20 passed。
- 已发到浏览器的内容仍在 DOM，核权竞态、其他关联页面、无 JS、真实身份与设备未验；活动服务未更新。完整回归须使用修复后的新快照和独立环境。

### W7 独立环境冻结回归（L184-FJ，阶段完成）
- FI 修复后的源码及测试已核对并复制到 `_scratch/l184-web-frozen-v2`，在副本内使用锁文件离线创建独立虚拟环境；发布路径预检 **2 passed、1 skipped**，完整 pytest 正运行，结果待出。演示准备脚本已改为要求此快照全量通过且内容不变，不能使用含已知缺陷的 v1 快照。
- 演示启动准备增加离线 `uv sync --locked --check` 和锁文件摘要检查，运行 Python 的隔离模式，并移除继承的邮件、研究库及模型服务变量；含空格的脚本路径以临时进程实际启动通过。依赖同步检查并不逐字节核验第三方包，演示尚未创建或验收。
- 另用临时代码、合成配置和替身服务验证启动绑定 `127.0.0.3:18967`、清除外部邮件／研究／模型变量、开启角色开关、使用独立数据库路径，以及代码被改后拒绝启动；该项不替代真实服务器启动和浏览器联验。
- 启动脚本在端口可连接后增加监听进程归属检查，防止把其他进程误报为新演示；在已有演示端口只读验证了同类进程识别，未改变该进程。新入口实际启动后仍需验证。
- FJ 全量 **1109 passed、1 skipped**，1 条依赖弃用提示；1,977 个快照文件测试前后摘要一致。以该快照和验证过的 v53 恢复点新建 `127.0.0.3:18967` 独立演示，实际启动时监听归属检查通过；角色 API 与 Chrome 双视口换号、审校意见恢复通过，见 `docs/tuesday-demo/frozen-demo-v2-result.json`。新版完整研究讨论路径、真实身份及实体设备未验，旧入口保留。

### A1 原型人工审校与发布界面（L184-FK，隔离验证）
- 独立 `ai_math_recommend` 原型题卡增加人工审校、审校历史与实验发布操作；使用服务端当前版本、审校回执和管理员门禁，冲突或结果不明时禁止盲目重复；同会话、同版本的未提交意见由标签页暂存。旧批准有未提交新意见时不能直接发布。
- 合成浏览器在 1100/390px 覆盖审校、重新打开后发布、草稿、冲突、换号隔离；独立 PostgreSQL 合成库由浏览器提交审校并发布，公开读取、改草稿和撤下通过，非管理员发布拒绝。登录状态为测试路由，API 使用真实校验的合成 bearer 身份；不是正式身份或真实数学批准。金标准校验 30/30；完整回归另行记录。
- 最终原型全量 **327 passed、8 skipped**、2 条依赖弃用提示；全量测试前后核对的网页与两份浏览器测试 SHA-256 一致，工作区并非冻结快照。首次误用缺少 Alembic 的系统 Python 得到 294 passed、6 skipped、1 failed，随后使用具备迁移依赖的独立环境重跑通过。最终 PostgreSQL 浏览器专项 1 passed，独立合成实例核对无其他客户端后停止。

### A2 冻结版研究社区联验（L184-FL，部分完成）
- 新受限演示的完全相同代码和 v53 数据源，在独立回环服务及合成账号下走通双视口问题检索、版本绑定审校、待审讨论与回复审核、原楼引用、通知、收藏及关注；未修改活动演示数据。v16/v17 因测试未充分等待导航和核权而在提交前中止，v18 修正独立脚本等待后通过。
- 1100px 主题提交及两个视口回复提交未触发鼠标请求，确认未发送后用键盘完成；不算点击或触屏通过。真实设备、身份及新版活动数据的写路径仍待验，详见 `docs/tuesday-demo/frozen-journey-record.md`。

### A2 冻结版治理联验（L184-FM，部分完成）
- 新受限演示相同代码及 v53 来源的独立副本，双视口完成举报、限制、本人申诉、原处理人回避、撤权拒绝、独立复核与撤销；举报回执和处理理由隔离通过。合成撤权由测试直接修改副本账号，非正式身份系统；活动演示未写入。详见 `docs/tuesday-demo/frozen-governance-record.md`。

### A2 导出期间内容失权保护（L184-FN，部分完成）
- 隔离 SQLite WAL 测试先复现导出快照读取后、返回前撤楼或将主题／专题转私有，旧实现仍返回 200 及原文；现返回前以新的站点事务和独立研究库快照重新构造并比较，内容或权限变化则返回不含下载文件的 409。另验证通知关联楼层撤下；数据正常增加也会触发重试，两次读取增加开销。
- 导出、研究角色与通知组合 **44 passed**；之后新增通知并发专项 **1 passed**。通知测试首次因测试夹具未启用 WAL 而锁库，改为 WAL 后通过。第二次检查后仍可能发生变化，跨库不是原子快照，活动冻结演示未更新；真实设备、完整导出范围和最终冻结版全量回归待验。

### A2 本人附件可选导出（L184-FO，部分完成）
- 默认仍下载原 JSON；可选 ZIP 包含 JSON 与当前可读、公开且上传者与楼层作者绑定均可证明的本人附件，包内路径使用附件 ID。总上限 100 个／20 MiB，超限拒绝；归属不明、待审、撤下和其他人文件不纳入。附件变更、撤下或换绑会在第二次读取时拒绝旧包。
- 增加整 20 MiB 附件边界测试；慢导出阻塞其他请求先复现，再将导出放入每进程最多两个工作线程，健康请求并发用例通过。最终导出、附件权限、回复可见、研究角色及通知组合 **90 passed**。Chrome 1100/390px 在独立合成库实际下载并检查 ZIP，无整页横向溢出，见 `docs/tuesday-demo/attachment-export-v4-result.json`；首轮 v1 的复选框布局不理想，v2 调整，v3 文案、v4 工作线程调整后分别复测。数据包内存生成、第二次核验后的竞态、真实设备、完整历史和最终冻结版全量仍待验，活动演示未更新。

### A0/A1 原型审校换号绑定（L184-FQ，部分完成）
- 合成测试先复现页面由 A 打开、凭据切为 B 后审校请求被记到 B；新界面提交审校及发布时携带打开时的会话标记，服务端对照实际凭据，格式错误、重复或切换时返回 409。旧客户端无标记仍沿用既有认证规则；此项并非全局强制授权。合成 Cookie、bearer、浏览器无通知换号及发布路径专项 **18 passed**。
- 隔离 PostgreSQL 中用合成 bearer 身份和测试登录状态，浏览器实际审校、发布、读取和撤下 **1 passed**；原型全量 **330 passed / 8 skipped**、金标准 **30/30**，测试数据库服务已停止。原型工作区不是冻结版本，正式身份、无标记客户端及请求认证之后撤权的竞态仍待验，不代表社区演示已集成。

### W7 导出修复后冻结回归（L184-FP，阶段完成）
- 新建 `_scratch/l184-web-frozen-v3`，源码与外部样例复制前后核对、在副本中离线恢复锁定环境；发布路径预检 **2 passed / 1 skipped**，完整回归 **1132 passed / 1 skipped**，1 条依赖弃用提示。2005 个快照文件及外部样例测试前后散列一致，详见副本 `result.json` 和 `pytest.log`。当前活动演示仍使用 v2；v3 不含后续 FR 注销修改。

### A2 注销私人记录清理（L184-FR，阶段验证）
- 注销事务清除本人当前头像、个人资料、角色与校验标记、收藏、主动关注、通知、赞同、主动屏蔽、上传绑定、验证令牌及会话；失败回滚、重复请求重新清理，并阻止向已注销账号生成系统通知。其他人的入向关系及数据不删除。
- 双视口 Chrome 在独立合成库实际提交，v53 四库副本核对两条帖子、已发表附件、一条研究审校意见及其他人记录保留，完整性和外键检查通过。所有状态的帖子、附件和修订、邮箱与密码摘要、治理记录、研究审校、本地草稿及备份仍保留；这不是完整物理删除，活动演示未更新。详见 `docs/tuesday-demo/closure-private-record.md`。
- 更改提示文案后首次相关组合为 **116 passed / 1 failed**，失败是测试仍匹配旧文案；更新断言后注销测试 **8 passed**，相关组合重跑 **117 passed**，1 条依赖弃用提示。

### A0 研究候选缓存边界补查（L184-FS，阶段完成）
- 合成站点显式配置实验研究角色、移除外层包装后，先复现候选问题 API 成功响应没有禁止缓存头；现有私有演示外层已有该保护。站点内层在角色保护开启时对动态响应设置 `private, no-store`，静态资源不受影响，保护关闭时不变。
- 覆盖问题、搜索、来源、站务列表及撤权错误响应，角色边界、页面守卫与阅读组合 **60 passed**。测试夹具状态和首次命令错误见 `docs/tuesday-demo/research-boundary-extra-cache.md`；这不是所有端点、真实代理或设备的验收，不能收回已发内容，活动演示与 v3 冻结版未更新。

### W7 最新工作区冻结回归（L184-FT，阶段完成）
- 建立独立 v4 快照，核对共享源码复制时及测试前后摘要，离线恢复锁定环境；预检 **2 passed / 1 skipped**，全量 **1150 passed / 1 skipped**，1 条依赖弃用提示，2022 个快照文件和外部样例测试前后不变。测试耗时 933.52 秒，结果与日志保留在 `_scratch/l184-web-frozen-v4`。

### W7 新冻结演示入口（L184-FU，阶段完成）
- 全量通过且摘要不变后，从 v53 恢复点准备全新四库及独立测试口令，以 v4 冻结代码启动 `https://127.0.0.4:18968/`；不复制 v2 活动数据，原 `127.0.0.3:18967` 仍正常响应。启动前门槛与环境隔离的合成检查、脚本语法检查通过。
- 实际入口验证审校、读者和站务 API 权限，新增账号导出与注销提示页面；Chrome 1100/390px 换号遮挡与审校输入恢复通过，见 `docs/tuesday-demo/frozen-demo-v4-result.json`。v4 活动数据完整写路径、真实设备及身份仍待验；不能将 v2 联验算作 v4 数据写入通过。

### A1/A2 v4 冻结代码研究与治理联验（L184-FV，阶段完成）
- 按 v4 演示代码清单和冻结快照核对后，以已核验的 v53 恢复点新建隔离副本；Chrome 1100/390px 均完成题号查找、版本绑定审校、待审讨论与回复审核、原楼引用、通知回楼、收藏和关注。1100px 主题鼠标提交成功，390px 主题和两种宽度的回复需在确认未发出 POST 后使用键盘回退；不认定鼠标或触屏稳定。
- 另一隔离副本在两种视口完成举报、限制、本人申诉、原处理人回避、模拟撤权拒绝及独立复核撤销，测试服务均已停止；活动演示与来源未写入，两个活动入口健康检查均为 200。详见 `docs/tuesday-demo/frozen-journey-v4-record.md`；活动数据、真实身份及实体设备仍待验。

### A2 本人新闻待审稿导出（L184-FW，部分完成）
- 本人导出新增 `original_news_drafts`，仅选当前账号非重复投稿回执所指、现仍为版本 1 且待审的新闻稿；他人重复投稿不能取得原稿，已编辑稿和无法验证回执的记录不纳入。导出仍明确列出新闻投稿未完整覆盖；判断依赖现行流程递增版本及回执可信，不构成原稿内容摘要证明。
- 先以两账号与重复投稿测试复现缺字段，再实现并验证损坏回执、编辑后排除，以及导出期间编辑返回 409；导出、治理、网页与研究权限组合 **99 passed**，1 条依赖弃用提示。Chrome 1100/390px 在合成库提交本人新闻并实际下载 ZIP，检查本人稿件、原有附件及窄屏布局，见 `docs/tuesday-demo/news-export-v1-result.json`。当前 v4 演示不包含此后续工作区修改；真实设备、历史改动和完整新闻导出待验。

### A2 新闻导出内容摘要（L184-FX，部分完成）
- 对新建、非重复的本人新闻投稿，在同一数据库事务的内部回执中保存导出字段 SHA-256；导出时摘要匹配才标记 `verified`，不匹配或格式无效则排除。无摘要的旧回执按既有版本规则导出并标为 `legacy_unverified`；摘要是非签名的，不能防止同时更改稿件和回执，也不能证明旧稿未被绕过版本改动。
- 摘要不改变对外投稿响应，重复提交响应保持一致。先复现缺少核验，再覆盖未递增版本的正文变化、无效摘要、旧回执及混合冲突回执；导出、治理、网页与研究权限组合 **100 passed**，其后增加混合回执断言并单独复测 **2 passed**。Chrome 双视口实际下载并核验新投稿摘要标记，见 `docs/tuesday-demo/news-proof-v2-result.json`。浏览器 v1 在等待文案前直接断言失败，v2 等待可见后通过；当前 v4 活动演示未包含该工作区修改。

### A0/A1 实验公开快照接入（L184-FY，部分完成）
- 新增默认关闭且生产环境不能启用的本机实验：社区只调用本机原型已批准快照接口，支持关键词、九个固定数学方向、公开详情、来源证据与 KaTeX；不读取候选接口或转发社区凭据。切回页面或恢复联网时重新比对，撤下、同版本投影变化或无法核对时隐藏旧列表／详情。已发送到浏览器的数据无法收回，持续停留、无 JS 和在途变化仍有窗口；本机对端未认证，不能作为正式部署。
- 新建隔离 PostgreSQL `cluster-v38` 和空合成库，通过真实原型 API 审校发布后，普通测试成员在社区双视口查找、阅读原文公式、来源与证据；修改候选不影响公开版，撤下后新请求及切回页面隐藏，**1 passed**、相关源码散列前后一致。社区角色、阅读及浏览器组合 **64 passed**，1 条依赖弃用提示；测试实例核对无其他连接后已停止。首次旧模板回归及已打开页面变化检查失败后修复，详见 `docs/tuesday-demo/public-catalog-record.md`。
- 仅合成身份与数据；独立编号尚不能发起社区关联讨论，统一搜索、抽卡、真实来源许可、真实人工批准、生产身份及新冻结全量回归仍未完成。v4 活动演示不含此代码。

### A0 实验公开快照 TLS 对端校验（L184-FZ，部分完成）
- FY 的明文回环只信任端口，缺少对端身份。现仅在 staging、角色保护、实验开关、合法本机端口和绝对路径证书均配置时启用；站点以 TLS 1.2+ 连接固定 `127.0.0.1`，只信任指定 CA／自签证书并核对 IP，不转发社区身份。生产环境、缺失配置、错误 CA 或错误 IP 均拒绝；配置和证书轮换需重新启动。没有修改独立原型的发布门禁。
- 缺证书测试先复现旧实现仍能读取，再修改后覆盖缺失证书、错误 CA 与错误 IP。新建隔离 PostgreSQL 合成库，真实原型自签 TLS 和社区浏览器完成发布、方向筛选、修改草稿与撤下 **1 passed**；社区角色与阅读组合 **67 passed**，各 1 条测试客户端弃用提示。相关源码测试前后散列一致，数据库实例在核对无其他连接后停止；截图和细节见 `docs/tuesday-demo/public-catalog-record.md`。
- 这只验证对端 TLS 身份，不证明对端管理员可信或数据本身获真实批准。证书与私钥的正式发放、轮换和保护、真实身份、生产部署、社区讨论关联及完整回归均未完成；v4 活动演示未更新。

### A1/A2 已批准快照关联已有讨论（L184-GA，部分完成）
- 默认关闭的公开快照实验中，讨论作者可关联本人已有公开主题；服务端复核会话、CSRF、发帖权限、公开主题与首楼，绑定当前批准投影摘要。版本变化、撤下、主题隐私或作者变化时不显示旧关联；标注为作者关联，不代表内容已获数学审校。
- 社区权限和浏览器组合 **70 passed**；新建独立 PostgreSQL 合成库，经真实 HTTPS 原型发布后双视口关联并打开讨论 **1 passed**，检查无其他连接后已停止测试实例。详见 `docs/tuesday-demo/public-catalog-record.md`。证书轮换导致关联隐藏、直接发起讨论和反向链接等限制均须另行解决；v4 活动演示未更新。

### A1/A2 讨论返回已批准问题（L184-GB，部分完成）
- 默认关闭的公开快照实验为公开讨论增加反向链接，服务端核对当前批准快照及作者关联，失效或上游不可用不显示。客户端切回或恢复联网时先隐藏重查；最多检查前 10 个关联，持续停留、无 JS 和在途变化有窗口。
- 合成社区组合 **70 passed**；补充双视口往返及 503 隐藏浏览器检查后专项 **3 passed**。不涉及编辑器或活动演示，真实身份、设备、完整分页及直接发起讨论待验。详见 `docs/tuesday-demo/public-catalog-record.md`。

### A1/A2 反向关联分页（L184-GC，部分完成）
- 讨论页每次核验最多 10 个关联，提供继续加载；失效记录不再永久阻挡后面的有效项，响应只暴露页码。切回及检查失败先隐藏旧结果。当前使用偏移分页，变动期间可能跳过或重复；最多 10001 页，正向列表仍限 100 条。
- 先复现 12 条失效关联导致无法找到有效问题；社区组合 **71 passed**，浏览器 503 断言增强后专项 **4 passed**，桌面和窄屏模拟已测。活动演示、真机、规模性能和稳定分页尚待完成。详见 `docs/tuesday-demo/public-catalog-record.md`。

### A1/A2 已批准问题发起讨论入口（L184-GD，部分完成）
- 问题页列出公开专题并进入现有发帖页面，区分需要前审的专题，明确两套问题编号不能混用；发布后作者手动关联，当前没有自动绑定或跨服务原子保证。未修改编辑器。
- 合成成员与站务完成子问题投稿、待审、审核、关联和双向跳转；双视口鼠标提交没有触发提交事件，核对未落库后用键盘完成，编辑器交互待后续处理。首次组合 **84 passed / 1 failed**，修订脚本后专项 **2 passed**、社区和研究贡献组合 **85 passed**（含键盘回退）；真实身份、设备和活动演示待验。详见 `docs/tuesday-demo/public-catalog-record.md`。

### A1/A2 投稿绑定已批准快照（L184-GE，部分完成）
- 从问题页进入现有发帖流程时保留当前投影摘要，提交前重新核验；主题和关联在社区同一事务内写入，待审不公开，审核后自动显示。回执绑定问题、快照及证书命名空间；重复提交不恢复已取消关联。可选择不关联，失败保留正文。未改变编辑器输入交互。
- 合成社区组合 **88 passed**；随后回执补充证书命名空间后绑定专项 **3 passed**，取消关联选项补测 **1 passed**。双视口完成投稿、审核和自动回链，鼠标提交未触发时确认未入库后键盘回退。上游与社区无跨服务事务、草稿从无上下文入口恢复不自动带绑定、真实身份及活动演示待验。详见 `docs/tuesday-demo/public-catalog-record.md`。

### A0/A1/A2 原型发布至引用回链（L184-GF，部分完成）
- 独立 PostgreSQL 17.12 空合成库和实际原型 TLS 服务完成版本审校发布；社区双视口从批准问题投稿、待审、审核、自动关联，再引用首楼、等待审核、回原楼和问题。候选修改不影响公开版，撤下后新读及切回隐藏；**1 passed**。两宽度本次均鼠标提交成功，不代表此前点击不稳定已解决。
- v11 首次路径完成但测试服务未及时退出而失败；v12/v13 限定临时服务优雅关闭后通过，仍记有关闭超时取消 0 任务日志及一条依赖弃用提示。v13 所列源码散列不变，核对无其他连接后测试实例停止。合成身份、真实设备、生产安全和活动演示仍待验；见 `docs/tuesday-demo/public-catalog-record.md`。

### W7/A0/A1/A2 新冻结与独立演示（L184-GG/GH，部分完成）
- v5 冻结因并行 L188 变动被拒；v6 复制核对通过，Python 3.13 离线缓存缺包后切换项目 Python 3.12。首次全量 **1208 passed / 1 skipped / 1 failed / 1 error**，两处 SQLite 临时目录磁盘满；D 盘定向复测 **2 passed**，原副本 D 盘全量重跑 **1210 passed / 1 skipped**，2129 文件前后摘要一致。详见 `docs/tuesday-demo/frozen-regression-v6-record.md`。
- 新建 `127.0.0.5:18969` 私有 v6 和隔离 PostgreSQL 原型合成发布服务；三类测试角色及双视口实际投稿审核与自动回链通过，两次需键盘回退，演示保留两条标记合成联验主题。单独停启后关联保留，v2/v4 进程未变。真机、真实身份、跨服务事务、完整活动引用治理路径及正式生产安全仍待验。

### A2 v6 活动入口引用与通知（L184-GI，部分完成）
- v6 独立活动演示以三类测试账号在桌面和窄屏分别完成合成主题待审、站务审核、读者引用首楼并待审、站务审核、引用回原楼、返回已批准合成题、审核通知回跳、收藏和关注动态。合成主题 5/6 各含第 2 楼引用；原有关注未改变，新增两个收藏及相关通知。
- 四次发帖或引用鼠标均未触发 POST，确认无请求后键盘回退；不代表鼠标或触屏通过。完整记录、脚本与截图见 `docs/tuesday-demo/frozen-demo-v6-community-record.md`。实体手机、跨端阅读、治理及真实身份仍待验。

### A2 v6 数据副本治理（L184-GJ，部分完成）
- 从活动 v6 四库逐个在线备份至独立副本，核对冻结代码，清空副本会话并建立合成测试账号。两个 Chrome 模拟视口完成举报、回执隔离、限制、申诉、原处理人回避、模拟站务撤权拒绝、独立复核及解除限制；公开资料不显示私有理由。
- 第二份副本复测申诉和复核页面，1100 与 390px 的页面宽度均不超过视口；活动 v6 不含测试账号或处理理由，原有服务进程不变。备份为四库顺序快照，角色变更只在副本直接模拟，真实身份、设备、跨库一致性和活动服务治理写入待验。详见 `docs/tuesday-demo/frozen-governance-v6-record.md`。

### W3/A2 v6 跨端读取核验（L184-GK，部分完成）
- v6 冻结代码以合成库产出访客、待审回复者、作者和公开回复者 API 投影，小程序读取模型在四种状态核对中文、公式、列表、表情替代文字、引用及附件可见性；旧 Flutter 独立副本四种身份、双宽度及附件观察 **12 passed**。旧 App 可见者仅列出小 PNG，3 MiB PDF 与 TEX 被筛除，故兼容未通过。
- 证书校验读取活动 v6 的合成引用，小程序模型与旧 App 双宽度组件可打开原楼（**2 passed**）；新已批准问题关联只在新接口，旧小程序和 App 没有该回链。原移动端源码、App 锁文件摘要保持不变；L169 仍按要求暂停。真实微信、移动设备、历史库及已批准回链待验，详见 `docs/tuesday-demo/cross-client-v6-record.md`。

### A1/A2 小程序已批准问题回链（L184-GL，部分完成）
- 新增讨论关联分页与独立只读问题页，显示公式及来源并能回到原楼；离开清除并在返回后重新核对。专项测试 6/6，全量 429 项成功退出；模拟微信客户端经证书校验联验 v6 合成数据。真实微信设备及暂停的 App 尚待验证，详见 `docs/tuesday-demo/mini-published-record.md`。

### A1/A2 小程序开发者工具检查（L184-GM，部分完成）
- 独立副本微信本地检查 19 WXML、3 WXSS、34 JS 零错误；微信开发者工具模拟器以合成响应显示新问题页、公式、来源及关联，程序化返回讨论第 2 楼并确认离页清空。automator 导航超时，CDP 有环境网络错误及弃用告警；真实接口、触摸和真机仍待验，详见 `docs/tuesday-demo/mini-native-record.md`。

### A1/A2 小程序模拟器与 v6 实际接口（L184-GN，部分完成）
- 独立微信开发者工具项目以测试身份及真实 `wx.request` 读取 v6 合成讨论、已批准演示题，程序化返回第 2 楼并核对离页清空；退出测试账号并清除副本会话。非触摸和真机，开发环境跳过合法域名检查并允许自签名证书；详见 `docs/tuesday-demo/mini-live-native-record.md`。

### A0/A1/A2 v6 数据副本研究到社区联验（L184-GO，部分完成）
- v6 代码清单核对及四库在线顺序备份；隔离副本中两种浏览器视口完成真实题号查找、来源及修订绑定测试意见、子问题待审、站务审核、成员引用原楼、通知及收藏关注，普通成员候选读取被拒。桌面主题鼠标提交成功，其余三次提交需确认无 POST 后键盘回退；真实身份、触摸、结构化贡献及活动演示完整路径待验，见 `docs/tuesday-demo/frozen-research-v7-record.md`。

### A2 活动 v6 导出账号隔离（L184-GP，部分完成）
- 两合成账号在证书校验 HTTPS 下导出本人主题或回复，同客户端换号后旧表单 403，结果排除对方合成楼层与邮箱；成功响应 no-store、nosniff 和 sandbox。第二次两会话均注销；首次作者会话令牌未保留，等待自然过期。附件 ZIP、完整历史及浏览器和真机不由本次实测证明，见 `docs/tuesday-demo/frozen-export-v6-record.md`。

### 私有演示操作脚本（L184-GQ）
- 新增当前 v6 桌面和 390px 宽度操作说明，区分只读步骤、会写入的演示步骤、真实候选与合成批准题、角色和已知点击问题；实际 v6 两种视口只读核对研究、问题回链、原楼、审核队列及导出入口，见 `docs/tuesday-demo/v6-demo-guide.md`。真实手机及新写入动作本轮未复测。

### A1/W3 小程序问题公式复制（L184-GR）
- 独立 LaTeX 字段在文本中未作为公式出现时补充展示，并纳入复制的原始问题；已定界的相同公式不重复，普通文字及代码不误判。专项 8/8，全量 431 passed / 1 skipped；开发者工具接 v6 合成题并拦截剪贴板调用验证，真机与人工点击待验，见 `docs/tuesday-demo/mini-formula-copy-record.md`。

### A1 网页公开问题独立公式展示（L184-GS）
- 修复正文普通文字含相同字符时独立 LaTeX 被误认为已显示的问题；按现有分隔符识别已展示公式并跳过代码、转义。合成上游与公开关联组合 27 passed，最终公式及双视口浏览器专项 14 passed；源码区保留，运行中 v6 未更新，详见 `docs/tuesday-demo/catalog-formula-record.md`。

### v7 冻结回归及暂停交接（L184-GT/GU）
- v6 冻结基线仅替换公开问题公式相关三文件，独立目录全量 **1223 passed / 1 skipped**，2129 个文件及样例测试前后不变。v7 独立演示脚本已准备但未创建实例或启动，用户要求暂停；具体状态与恢复步骤见 `docs/tuesday-demo/HANDOFF-2026-12-01-v7.md`。
