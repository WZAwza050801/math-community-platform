**项目** ai_math_recommend　**版本** v0.1 方案稿　**基线** `master@9237b7a`　**日期** 2026-11-29

面向中文数学研究社区，把已有的开放问题抽卡系统扩展为可长期引用的研究讨论平台。保留抽卡、问题卡、来源证据和人工核验。第一批社区功能围绕已发布的问题卡展开，支持中文解读、具体子问题、局部结果、反例、文献补充和尝试记录。首发使用现有 FastAPI、SQLAlchemy 和 PostgreSQL，公式用 MathJax，账号通过受管理的 OpenID Connect（OIDC）接入。

Math Stack Exchange（Math SE）提供综合数学问答的交互与治理参考。MathOverflow（MO）提供研究级提问与选题规范。Stacks、Stacks Editor、PageDown、MathJax、MathLive 和 Stack Exchange Data Explorer（SEDE）提供可分别评估的代码或技术参考。公开功能、平台工程披露与本项目的设计提案在对应段落中注明。账户范围包括登录身份、公开资料、会话、收藏和审计。本文可供产品、工程和版主共同拆分开发与验收任务。

# 1. 竞品与开源项目的可用范围

| 项目 | 公开实现或规则 | 本项目做法 |
| - | - | - |
| Math SE | 面向各水平用户的数学问答，包含标签、投票、采纳、编辑、声望、审核队列等。 | 参考高密度列表、专业标签、文本编辑、版本和治理。把内容主体换成问题卡与可引用的研究贡献。[导览](https://math.stackexchange.com/tour) · [帮助中心](https://math.stackexchange.com/help) |
| MathOverflow | Stack Exchange 托管的研究级问答。欢迎围绕著名开放问题提出有研究背景的具体问题。 | 借鉴选题标准和提问模板。将对应子问题、进展和文献长期聚合到问题卡。可链接已有讨论。[选题规则](https://mathoverflow.net/help/on-topic) · [开放问题政策讨论](https://meta.mathoverflow.net/questions/360/what-should-be-the-policy-on-open-problems-on-mo) |
| Stacks | Stack Overflow 的 MIT 许可设计系统，提供组件、样式和用法。 | 参考列表、标签、表单、提示和版主队列。可单独引入所需组件并保留许可证，自定义版式、字体和色彩。[源码](https://github.com/StackExchange/Stacks) |
| Stacks Editor | MIT 许可，提供富文本和 Markdown 编辑模式。公式支持请求仍开放。 | 用于研究编辑交互和工具栏。若后续考虑集成，先用本项目公式样本验证预览以及两种模式来回切换时的源码保真。[源码](https://github.com/StackExchange/Stacks-Editor) · [公式议题](https://github.com/StackExchange/Stacks-Editor/issues/250) |
| PageDown | Stack Exchange 公开的 Markdown 编辑器和转换器，展示这一套编辑体验的早期实现。 | 借鉴源码与预览的交互。新代码使用维护中的 Markdown 解析器。复用旧代码前逐文件核对许可证和依赖。[源码](https://github.com/StackExchange/pagedown) |
| MathJax | Apache-2.0 开源排版库。Math SE 教程记录了单美元符号与双美元符号的语法。 | 采用同一输入习惯。问题卡详情、编辑预览与讨论正文共用渲染规则。[源码](https://github.com/mathjax/MathJax) · [Math SE 教程](https://math.meta.stackexchange.com/questions/5020/mathjax-basic-tutorial-and-quick-reference) |
| MathLive | MIT 许可的可视化公式输入组件，支持移动端虚拟键盘及 LaTeX 导出。 | 做可选「插入公式」工具。在同一编辑框的光标处插入 TeX，正文与预览继续使用统一格式。[源码](https://github.com/arnog/mathlive) · [插入与读取公式](https://mathlive.io/mathfield/guides/interacting/) |
| Stack Exchange API 与 SEDE | API 暴露站点内容及公开字段。开源 SEDE 提供数据探索工具。 | 用 API 为链接补充来源元数据。分析端只使用经过审查的公开视图或脱敏快照，分别管理访问权限。[API](https://api.stackexchange.com/docs) · [SEDE 源码](https://github.com/StackExchange/StackExchange.DataExplorer) |

中文优先体现在题意解读、标签、搜索、运营和文献导读。保留英文原文、别名和 DOI。用户可用「黎曼假设」或 Riemann hypothesis 找到同一卡。Math SE 的非英语发帖讨论与 Stack Exchange 的独立站点本地化政策涉及不同层面，产品定位以中文研究流程本身的价值为依据。[Math SE 非英语发帖讨论](https://math.meta.stackexchange.com/questions/35656/what-is-math-ses-policy-on-posts-in-languages-other-than-english) · [Stack Exchange 非英语站点说明](https://area51.meta.stackexchange.com/questions/32701/why-were-sites-in-other-languages-accepted-before/32702)

# 2. 当前仓库和上线边界

| 区域 | 仓库现状 | 上线前处理 |
| - | - | - |
| 前端 | 单文件 `apps/web/index.html` 由 FastAPI 托管。卡片的 LaTeX 字段显示为转义文本。 | 先把详情、分享链接、公式组件和编辑预览拆成可复用模块。有多条交互流后再评估前端框架，保持 API 合同稳定。[前端](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/web/index.html#L291) |
| 数据库 | `cards` 保留结构化查询列和 Text 卡片正文。`card_versions` 保留版本快照。默认 SQLite，可配置 PostgreSQL。启动时调用 `create_all`。 | 引入 Alembic 迁移、PostgreSQL 集成测试、发布版本指针和公开 DTO。初期保留已有卡片格式，社区数据走独立表。[模型](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/models.py) · [启动](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/main.py) · [数据库决策](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/adr/ADR-014-dev-sqlite-prod-postgres.md) |
| 公开读取 | 原型抽卡允许 `scored` 与 `published`。通用列表可按生命周期查询，详情与版本读取走通用卡路由。README 记录 30 张金标准卡待核验。 | 上线入口统一读取通过发布门禁的快照。公开搜索、抽卡、直链、缓存、导出都服从同一规则。内部继续用独立权限预览候选卡。核验完成后通过正常发布流程形成公开种子内容。[抽卡路由](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/routers/draw.py) · [卡片路由](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/routers/cards.py) · [README](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/README.md) |
| 管理写入 | 导入、审核、生命周期和发布路由已有。所查审核与发布路由尚未接入账号授权，审核者字段使用 `human:<名字>` 格式。 | 入口角色与对象权限双重校验。审核者身份来自已认证会话，由服务端记录。生产导入保留在受控管理入口，批量覆盖需有预演和回滚方案。[导入](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/routers/admin.py) · [审核](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/routers/reviews.py) · [发布](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/routers/lifecycle.py) |
| 采集与部署 | `run_once.py` 为一次性候选生成入口，Compose 主要给出数据库开发骨架。 | 独立运行 worker 和调度器，候选仍走规则、证据和审核。数据库仅在私网可达，生产配置从密钥服务注入。[worker](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/worker/run_once.py) · [Compose](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docker-compose.yml) |

卡片原始陈述及已绑定证据采用追加和新版本。每条关于数学状态的判断绑定证据，未找到证明时保留不确定状态，部分解决记录适用范围。社区投票只表达贡献的有用程度。发布由现有状态机和 `gate-p7` 控制，新审核流把人工批准与具体候选版本绑定。自动采集、模型草稿和社区帖子都可提供候选证据，由具备权限的审阅者核验后进入卡片版本。[领域模型与门禁](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/02_DOMAIN_MODEL_AND_SCHEMA.md) · [发布门禁 ADR](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/adr/ADR-012-human-approval-before-publish.md) · [仓库工作约定](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/AGENTS.md)

# 3. 社区功能映射和版本范围

**A** 表示公开试点。**B** 表示验证试点后逐步开放。**C** 表示等社区与运维规模证明有需要时再做。范围覆盖两个站点公开可见、与本项目有关的用户和管理功能族。

| 功能 | 借鉴点与本项目交付 | 阶段 |
| - | - | - |
| 首页与浏览 | Math SE 的列表、活跃排序、标签入口。首页设抽卡和研究探索两个入口，显示学科、已核验状态、更新日期与贡献数。提供最新、最近更新两个排序。 | A |
| 搜索与分类 | 学科标签、过滤器、相关主题。沿用九类 taxonomy，增加中英文别名，支持标题、关键词、DOI、学科和经核验状态筛选。后续提供标签关注、说明和别名治理。 | A/B |
| 详情与分享 | 可分享永久链接、独立内容锚点、历史版本。页首先展示题意、原文、核验日期与核心证据。研究贡献、引用、变更时间线各有稳定链接。 | A |
| 提问与回答 | MO 强调范围明确和研究背景。发帖时选择「具体子问题」「解读」「局部结果」「反例」「文献补充」「尝试记录」。要求写明范围、上下文、引用或可检查推导。 | A |
| 评论与讨论 | 短评论用于澄清、勘误和追问。可独立被引用的数学内容作为贡献发布。私信、实时聊天室和全站聊天等有明确场景再评估。 | A/C |
| 采纳、置顶与汇总 | 允许编辑将一条贡献标为精选并给出理由。研究摘要可汇总数条有证据的进展。卡片的数学状态只通过审核流程更新。 | B |
| 投票、声望和徽章 | 先提供「有帮助」单票，可撤回，禁止自投。上线后再按经复核的文献整理、勘误和审阅评估声望与徽章。治理权限由角色授予且可撤销。 | A/C |
| 收藏、关注与通知 | 收藏默认私有。关注后接收可退订的站内更新。先做站内收件箱，后做合并邮件、提及和标签关注。 | A/B |
| 用户资料 | 昵称必填，简介、机构、主页或 ORCID 自愿公开。允许改昵称，稳定 ID 保持引用。提供个人贡献列表、账号数据导出和注销入口。 | A |
| 编辑与修订 | 作者可修订贡献并注明原因，版主可处理违规内容，历史修订按权限显示。后续接受建议编辑和公开时间线。问题卡原始陈述保留独立证据路径。 | A/B |
| 举报、审核与申诉 | 理由包含垃圾内容、骚扰、范围不符、未核验的解题声称和隐私。版主可要求补充、隐藏、恢复或限流，填写理由并告知作者。申诉由另一位有权限的人员复核。 | A |
| 重复、迁移、关闭与保护 | 同题先提出关联，精确核验后由编辑归并并保留旧链接。区分相同问题、特殊情形及相关方向。关闭讨论、暂时锁定和限制新人发言仅在对应场景启用，记录期限与恢复条件。 | A/B |
| 社区规则、Meta 与协作 | 首发有公开发帖指南、行为规则、版主联系方式和申诉入口。有持续规则争议再引入 Meta 讨论区、协作 Wiki 和社区版主任命流程。 | A/B |
| 悬赏、广告与推荐 | 暂缓声望悬赏。若有具体需求，可试办编辑邀请的定向征集，例如补齐某卡的文献或反例。抽卡推荐继续沿用项目评分版本，社区活跃度单独展示。 | C |
| 新手引导和草稿 | 提供发帖模板、写作预览与草稿恢复，示范把问题拆成可验证的子问题。首发可为已登录用户在当前设备暂存草稿，并提供清除入口，跨设备同步按账户私有数据管理。 | A/B |
| 内容传播 | 公开卡提供规范 URL、站点地图与分享摘要。隐藏内容从搜索入口和外部索引排查中移除。订阅源与公开 RSS 等后续按需求评估。 | A/C |
| 账号与社区管理 | 管理端支持成员停用、角色撤销、账号申诉和操作审计。公开贡献页、站内通知与私有账号设置各有访问边界。版主选举与公共声望榜在长期运营后评估。 | A/C |
| 外部互通与数据 | 链接 Math SE/MO、论文及档案库。上游条款允许时做元数据导入。后期评估公开 API、下载与公开数据探索。跨站自动发帖、跨站账号联动和公开原始行为数据留待独立立项。 | A/C |

功能参考见 [Math SE 帮助中心](https://math.stackexchange.com/help)、[搜索](https://math.stackexchange.com/help/searching)、[收藏](https://math.stackexchange.com/help/saves)、[审核队列](https://math.stackexchange.com/help/reviews-intro)、[权限](https://math.stackexchange.com/help/privileges)、[重复问题](https://math.stackexchange.com/help/duplicates) 和 [MO 选题规则](https://mathoverflow.net/help/on-topic)。

**试点运营。** 从 30 张金标准卡中选择 5–10 张证据齐全、已完成逐卡核验的卡。每张附一个能推进的小问题。先由编辑邀请小组参与，再逐步开放注册。先观察 30 天内新增可引用贡献的卡片数、首条有效贡献的等待时间、回访参与率和审核积压。记录样本量和分母，按周复盘。AI 辅助贡献由作者明确标注并对推导和引用负责。涉及「已证明」的主张以待核验状态展示，经过专家审核后才可以变更卡片状态。Math SE 与 MO 的官方 AI 发帖规则分别适用于各自站点。[Math SE AI 规则](https://math.stackexchange.com/help/gen-ai-policy) · [MO AI 规则](https://mathoverflow.net/help/gen-ai-policy)

# 4. 网页编辑、数学公式与无障碍

1. **正文格式。** 存储 UTF-8 Markdown + TeX 原文，为内容注明格式版本。使用 `$...$`、`$$...$$`，支持行内、块级、矩阵、对齐和分段函数。普通货币符号可转义，代码围栏与行内代码保持字面显示。卡片现有的独立 LaTeX 字段按其语义渲染，保留原文查看入口。[MathJax 分隔符](https://docs.mathjax.org/en/latest/input/tex/delimiters.html)

2. **编辑与预览。** 首发用原生文本框、撤销、公式帮助与实时预览。Markdown 解析阶段识别数学片段并保留反斜线和下划线。预览与已发布内容复用同一转换规则。输入停止短暂间隔后更新预览，动态渲染只处理变化容器，替换前清理已排版节点的记录，防止快速输入时旧内容覆盖新预览。[MathJax 动态内容](https://docs.mathjax.org/en/stable/advanced/typeset.html)

3. **可视化输入。** 第二步以对话框装载 MathLive `<math-field>`。提供分数、根号、积分、矩阵等模板。按确认后读取 LaTeX，按行内或块级模式插回正文选区，保留撤销和焦点。验证中文输入法组合、移动端键盘和触屏，不熟悉 LaTeX 的用户也能完成第一条数学内容。[MathLive 虚拟键盘](https://mathlive.io/mathfield/guides/virtual-keyboard/)

4. **渲染边界。** Markdown 禁用原始 HTML，渲染结果按白名单清理。公式使用限定 TeX 包及 MathJax 安全扩展，限制尺寸、宏展开和预览资源。依赖锁版本并使用项目托管的静态资源，CSP 约束来源。卡片正文、帖子、注释和后台预览遵守同一套规则。[MathJax 安全扩展](https://docs.mathjax.org/en/latest/options/safe.html)

5. **验收。** 两条真实卡片在桌面和手机可读。中文与行内公式不挤压，长公式局部滚动，错误公式保留源码供修复。初稿、重载、重新编辑、发布后公式等价。覆盖中文输入法、键盘操作、屏幕阅读器、货币符号、代码段和长矩阵。含恶意或超限内容时页面应安全降级，仍允许作者修正。

# 5. 后端和数据库

## 5.1 模块与数据结构

保留 FastAPI 模块化单体和 PostgreSQL 主库。用独立模块处理身份、研究内容、互动、治理和后台任务。每张卡有稳定 `problem_id`。每条贡献用独立 ID 指向一张卡，并可记录讨论所依据的卡片版本。Markdown 正文与修订一起保存，公开 API 返回经过字段白名单筛选的视图。

| 领域 | 既有表或拟新增表 | 关键字段与约束 |
| - | - | - |
| 问题卡 | `cards`、`card_versions`、`card_publications` | 卡 ID 不变。`(problem_id, version)` 唯一。发布指针引用同一卡的指定版本。临时下架用发布可见性控制，保留审核与证据。 |
| 身份与资料 | `users`、`user_identities`、`user_profiles`、`user_roles`、`sessions` | OIDC 的 `(issuer, subject)` 唯一。内部用户 ID 与公开标识分离。公开 API 只读资料白名单。 |
| 数学内容 | `contributions`、`contribution_revisions`、`comments`、`citations` | 贡献记录卡片、类型、作者、可见性及当前修订号。修订含原文、作者、原因与时间，`(contribution_id, version)` 唯一。引用保留 DOI/URL 和页码或定理号。 |
| 学科与关联 | `tags`、`tag_aliases`、`card_tags`、`card_relations` | 标签有规范 slug 和双语别名。关系记录证据、审阅人与关系类型。重复关系保留来源与跳转，特殊情形保留独立页面。 |
| 互动 | `votes`、`bookmarks`、`subscriptions`、`notifications` | 用户与目标组合唯一。收藏和订阅内容按本人权限读取。通知按事件与收件人去重。 |
| 审核 | `card_reviews`、`reports`、`moderation_actions`、`appeals`、`audit_events` | 卡审核绑定卡片候选版本。举报内容默认仅处理人员可读。治理事件记录操作者、对象、理由、结果和时间。 |
| 后台任务 | `jobs`、`outbox_events`、`source_sync_runs` | 保存幂等键、状态、到期时间、租约和重试次数。可追踪来源、触发方式及操作结果，错误信息做脱敏。 |

生产数据库用私网、TLS、加密存储和托管备份。应用运行角色只获得必须的数据权限，迁移、分析和备份角色各自授权。身份数据单独使用私有 schema。运维报表使用最小权限视图。可按需追加数据库行级策略，前提是用连接池和实际运行角色验证策略生效。[PostgreSQL 行级安全](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

## 5.2 事务、迁移与索引

- **发布事务。** 锁定卡片或使用版本条件更新，在同一事务中验证候选版本、人工审核身份、现有门禁和合法状态迁移，再写版本快照、公开指针及 outbox。并发修改时返回 409 并提示重读。内容有实质变化时重新审批。历史审核作为审计材料保留，只有能验证身份并绑定候选版本的批准才可用于新发布。[现有发布路由](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/apps/api/app/routers/lifecycle.py) · [门禁实现](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/packages/domain/src/ai_math_domain/publish_gate.py)

- **公开读取。** 探索、详情、抽卡、搜索、分享元信息和缓存都由同一公开指针及可见性决定。提交贡献、版本和通知事件使用同一事务。客户端重试按幂等键去重。缓存或索引消费者按旧版本失效并防止乱序覆盖。下架后新请求即时拒绝，搜索索引在更新前也要检查可见性。

- **迁移。** 用 Alembic 建立现有表的基线。先在 PostgreSQL 测试库复现 SQLite 样本，核对记录数、版本链、JSON 校验、证据摘要与门禁结果。生产采用「扩表、回填、切读写、后续清理」，迁移由单次发布任务执行。大表索引单独安排，应用版本暂时兼容新旧列。保留可审计的导入清单和回滚点。持续运行金标准校验、全量测试和 PostgreSQL 集成测试。[现有运维手册](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/11_OPERATIONS_RUNBOOK.md) · [Alembic](https://alembic.sqlalchemy.org/en/latest/)

- **索引与中文检索。** 先建卡片学科与更新时间、贡献的卡 ID 与可见性、工作队列的状态与可运行时间等组合索引。DOI 与别名做规范化精确匹配。中文短词用别名字典和有限范围的包含搜索，评估 `pg_trgm` 对实际中英文词表、短查询与标题的命中，用样本测量召回和查询计划。再决定中文分词或独立搜索服务。独立索引只收公开字段。[pg_trgm](https://www.postgresql.org/docs/current/pgtrgm.html)

## 5.3 API 与权限

| 接口族 | 调用者与边界 |
| - | - |
| `GET /api/public/cards`、`/api/public/cards/{id}`、`/api/public/draw`、公开贡献与搜索 | 匿名可访问。仅返回公开版本、公开贡献和许可展示的来源字段。分页和筛选统一。 |
| `/api/me`、收藏关注、导出和注销 | 登录用户仅能访问本人数据。导出、注销和敏感资料修改要求近期重新认证。 |
| `POST /api/cards/{id}/contributions`、评论、投票、举报 | 登录后检查目标可见性、角色和对象所有权。限制负载，支持幂等重试。版主治理和留痕走专用管理入口。 |
| `/api/moderation/*` | 版主处理举报、内容可见性与申诉。权限可撤销，站内通知记录处理结果。 |
| `/api/admin/cards/*`、数据源、导入、审核与发布 | 按编辑、核验者、发布者分权。以会话或专用服务身份写审计。核验与发布仅人工授权账号执行，worker 只能提交候选。旧原型路由移到受保护入口或完成兼容迁移。 |

对浏览器、管理和 worker 分别建立权限测试。公开接口返回通用的未找到结果以避免暴露内部卡片。开发和测试工具文档可继续使用，生产后台与调试入口经独立访问控制。

# 6. 服务器部署、调度与恢复

## 6.1 Stack Exchange 的公开做法

2025 年公共站点迁移工程文披露了从物理机房过渡到容器与 Kubernetes 的过程，使用 Terraform 让测试环境接近生产，SQL Server 在该迁移方案中单独处理。2026 年网关工程文记录了公共网络的入口性能测试、GKE 使用背景，以及公司在 GCP 和 Azure 的运行情况。另有工程文章描述了 Redis 缓存和 SQL 数据访问的历史做法。这里可借鉴环境一致性、入口压测与分层，具体数据库拓扑、当前备份安排和逐站调度配置以公开披露为限。[公共站点迁移](https://stackoverflow.blog/2025/08/28/moving-the-public-stack-overflow-sites-to-the-cloud-part-1/) · [入口网关](https://stackoverflow.blog/2026/05/06/how-we-replaced-nginx-ingress-at-stack-overflow/) · [历史工程实践](https://stackoverflow.blog/2021/12/22/best-practices-can-slow-your-application-down/)

## 6.2 本项目的首发拓扑

```mermaid
flowchart LR
  U["浏览器"] --> G["HTTPS 入口与静态缓存"]
  G --> A["FastAPI"]
  G --> F["网页与公式静态资源"]
  A --> I["OIDC 身份服务"]
  A --> D[("私网 PostgreSQL")]
  S["托管定时调度"] --> J
  A --> J["任务与事件记录"]
  J --> D
  W["后台 Worker"] --> D
  W --> X["授权文献来源与通知服务"]
  D --> B["加密备份与时间点恢复"]
```

生产与预发布使用各自的数据库、密钥、域名和 OIDC 客户端。首发选单区域托管容器和托管 PostgreSQL。Web 进程保持无状态，登录会话与队列进度用共享存储。私有、管理、草稿与个性化响应禁用共享缓存，公开静态资源按版本缓存。API 容器设存活和就绪探针，数据库异常由就绪探针反映。按实测流量调整 Web 实例，预算允许时至少两个实例覆盖滚动发布；预发布在部署前跑核心读写与公式场景。[FastAPI 部署指引](https://fastapi.tiangolo.com/deployment/concepts/)

## 6.3 任务怎么运行

| 队列 | 触发与约束 |
| - | - |
| 文献来源同步 | 调度器按来源策略触发，沿用来源启用审批和原有连接器。每源并发与速率单独限制，缓存游标，使用明确的 User-Agent，遵守 `Retry-After` 与上游 API 的 `backoff`。失败只影响该源。 |
| 候选生成与状态复核 | 同步成功或到达复核时间后入队。由来源对象、快照和任务版本组成幂等键。产出候选、状态证据或复核建议，留给人工工作流。 |
| 站内通知、邮件、索引 | 从事务 outbox 投递。按事件与收件人或索引版本去重，遵守关注开关与撤回。候选卡和未公开内容无公共通知与索引事件。 |
| 清理、导出与注销 | 按保留政策定时运行。导出写临时加密对象，过期清除。注销清理可重试，记录已完成的系统和备份到期时间。 |

定时服务只提交任务，worker 用短数据库事务领取，避免长时间占用连接。首发可用 PostgreSQL `FOR UPDATE SKIP LOCKED` 领取，完成领取后记录租约、运行编号和超时。失败使用指数退避和抖动，超过上限进入待处理队列。租约过期可重新领取，结果落库前校验租约所有权，写入通过幂等约束和唯一键控制重复。对可能已发给外部服务的操作使用供应商幂等键或人工核对，避免重试时重复发信。对采集、通知与维护任务分别限流，后台扩容以队列最老任务的等待时间为主要信号。租约积压或数据库争用持续高于目标时，再评估托管消息队列。[PostgreSQL SELECT](https://www.postgresql.org/docs/current/sql-select.html) · [Stack Exchange API 限流](https://api.stackexchange.com/docs/throttle) · [仓库采集与复核约定](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/11_OPERATIONS_RUNBOOK.md)

## 6.4 监控、备份、扩容和回滚

- **初始目标。** 公测候选目标为月可用性 99.5%，关键公开 API 在正常试点负载下 p95 小于 500 ms。用预发布压测校准。分别观察 5xx、路由时延、数据库连接、队列等待、采集退出原因、审核积压和备份状态，不记录原始讨论正文与凭据。

- **恢复。** 托管 PostgreSQL 启用每日备份和 WAL 时间点恢复。建议首发设 RPO ≤ 15 分钟、RTO ≤ 4 小时，备份保留 35 天。首次公测前在隔离环境恢复一次，随后按季度演练，核对卡片版本、审核记录、对象存储、注销记录重放与应用启动。只有实测达到才承诺目标。[PostgreSQL PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)

- **发布。** 先迁移、再小流量放量、最后扩大流量。新社区和公式渲染可按独立功能开关逐步启用。故障时先停相关 worker、收敛写入并回退兼容的应用版本。涉及数据修复先复核版本、事件及可见性，优先用可追溯修复迁移。恢复到历史备份后，在重新对外提供服务前重放到期的隐私删除与下架记录。

- **扩容信号。** Web 延迟持续超标且 CPU 是瓶颈时增加副本。先看查询计划与连接池，再考虑读副本和更复杂缓存。采集或通知压垮同一数据库时，优先分离任务并发和连接预算。引入多区域及 Kubernetes 前，提交基于负载、恢复要求、预算与维护能力的 ADR。

# 7. 用户资料、账户和内容保护

Stack Exchange 的公开隐私声明说明了所收数据类别、公开资料与用户贡献的可见性、用途和用户权利。公开材料没有给出可用来照搬的账户表结构、口令哈希参数或密钥配置。以下为本项目的字段与控制方案。[Math SE 隐私政策](https://math.stackexchange.com/legal/privacy-policy) · [MO 隐私政策](https://mathoverflow.net/legal/privacy-policy) · [Math SE 账户删除说明](https://math.stackexchange.com/help/deleting-account)

## 7.1 账户存储与保留

| 数据 | 最小字段与访问 | 建议保留策略 |
| - | - | - |
| 公共资料 | 公开 ID、昵称。简介、机构、ORCID、主页由本人选择公开。公开资料接口用固定字段列表。 | 用户可修改或撤下。注销时按已公布政策移除个人资料，保留内容的可解释署名方式。 |
| 登录身份 | 内部用户 ID、OIDC `issuer` 与 `subject`。只有验证、通知或客服确有需要才保存邮箱。私有字段与业务日志隔离。 | 活跃账户期间保留必要身份记录。注销时撤销会话并删除或依法限制保留。 |
| 会话和凭据 | Cookie 保存不可预测会话标识。服务端存会话摘要、撤销状态、账户、创建和过期时间。身份供应商处理登录凭据，应用通常只需短时交换令牌。 | 普通会话建议闲置 7 天、最长 30 天。管理会话建议闲置 30 分钟、最长 12 小时。退出、停用和异常处置应即时撤销。 |
| 公开内容和修订 | 正文、引用、公开作者标识、发布时间与允许公开的历史。需要隐藏的修订在公开接口、搜索和缓存一并撤下。 | 由公开内容许可与隐私规则共同决定。按请求处理贡献与署名，并保持聚合页可读。 |
| 私有行为 | 收藏、关注、草稿、通知偏好、导出请求。默认仅本人或经审批客服可读。分析使用聚合或去标识结果。 | 收藏等按账户生命周期。导出下载建议 24 小时有效。完成留痕与清理分开。 |
| 日志与敏感审计 | 请求 ID、时间、路径模板、结果。仅在处理攻击与滥用确有必要时保存受限 IP 记录。审核与管理日志记录必要变更及操作者。 | 初始建议访问日志 30 天，安全日志 90 天，管理审计 365 天，备份 35 天。正式期限由用途和适用规则确认。 |

注销流程包括身份复核、撤销会话与令牌、清理身份和私人行为、处理公开内容与署名、下发搜索和缓存删除、通知身份等供应商，并记录完成情况。到期备份按周期淘汰。恢复旧备份时先重放保留与删除记录。用户导出前重新认证，导出包排除他人的隐私和内部安全信息。

## 7.2 认证、授权和运营

- 使用 OIDC 授权码流程加 PKCE。验证签发方、受众、签名、时效、state 和 nonce，绑定稳定身份。账号合并须在双方控制权得到验证后进行。会话使用 `Secure`、`HttpOnly`、适当的 `SameSite` Cookie 和写请求 CSRF 防护。登录与提权后轮换会话标识。[OIDC Core](https://openid.net/specs/openid-connect-core-1_0.html) · [OWASP 会话管理](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)

- 审核者和管理员启用 MFA，优先使用抗钓鱼认证。分配可撤销角色，定期复核权限。举报与账户支持按职责隔离。敏感资料读取亦记录审计。日常路径采用托管认证。若明确决定自管口令，另做安全设计，采用 Argon2id 加唯一盐、限流、一次性重置和无账号枚举响应。[NIST 认证保障级别](https://pages.nist.gov/800-63-4/sp800-63b/aal/) · [OWASP 口令存储](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

- 密钥由托管密钥服务和环境隔离。数据链路与备份加密，按风险为高敏字段增加独立加密。日志、分析、模型调用和外部监控统一去除邮箱、令牌、Cookie、举报附件等。模型只接收明确允许的数学内容。试点先支持链接，上传功能单独引入私有对象存储、权限、大小限制与内容检查。

- 公开发帖前列明隐私政策、内容使用许可、用户查询及注销入口，以及数据处理供应商。若面向中国大陆用户，确定经营、部署、日志及供应商位置后，评估适用的个人信息告知、处理依据、保护措施、用户权利和跨境条件。期限与托管区域由负责人结合实际运营确认。[《个人信息保护法》](https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_f374e8245320413181742e6d1baf4366.html) · [《促进和规范数据跨境流动规定》](https://www.cac.gov.cn/2024-03/22/c_1712776611775634.htm)

# 8. 外部内容接入与引用

默认保存公开 URL、站点、帖 ID、标题、作者显示名、来源版本或访问日期，并为每条卡片链接记录来源类别。通过官方 API 取元数据，遵守配额、缓存、退避和 API 条款。采集接入 `packages/connectors` 和来源注册表，启用由人工审批。网上的声称作为待核实线索，关键结论回到原论文、正文或其他合适的原始证据。[Stack Exchange API](https://api.stackexchange.com/docs) · [配额与退避](https://api.stackexchange.com/docs/throttle) · [API 使用条款](https://stackoverflow.com/legal/api-terms-of-use) · [来源规范](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/03_DATA_SOURCE_REGISTRY.md)

如果复制正文、翻译或分发帖子，逐版本核对内容许可。Math SE 和 MO 帮助中心列出按贡献时间适用的 CC BY-SA 2.5、3.0、4.0。署名时保留作者、题名、来源链接、许可证链接和改动说明，并按适用许可处理相同方式共享。代码许可证与帖子许可证分开记录。论文图片、题目汇编和第三方内容独立核对权利。首发以链接和自写解读为主，公开导出只包括确认允许分发的数据及出处清单。[Math SE 内容许可](https://math.stackexchange.com/help/licensing) · [MO 内容许可](https://mathoverflow.net/help/licensing)

面向研究者的引用入口提供卡片固定链接、版本号、贡献链接、作者公开署名和引用时间。若源站内容删除或许可记录存疑，停止导入或更新公开副本并安排人工处理。站内撤稿、隐私移除、审阅记录及公开搜索索引应由同一事件驱动，方便审计与重放。

# 9. 交付顺序与验收

| 批次 | 实现范围和仓库落点 | 完成条件 |
| - | - | - |
| A0 公开边界与身份 | `apps/api` 新增认证、对象权限及公开读取层，引入 Alembic 和 PostgreSQL 测试。先迁移卡片版本与发布指针。把导入、审核、发布和内部预览纳入角色控制。 | 未登录和普通账户无法用直链、抽卡、搜索、历史 API、错误响应或缓存看到候选与内部审核。人工身份从会话取得。旧批准无法为修改后的候选授权。原有金标准和门禁测试通过。 |
| A1 研究卡公开试点 | `apps/web` 做探索、卡片详情、MathJax、分享链接与中英别名。编辑核验并发布 5–10 张真实卡。 | 发布后的首次请求能读到正确版本，修改草稿不影响公开版。下架后详情、抽卡、搜索和缓存一致。公式跨设备可读，原文、中文解读与证据能跳转。 |
| A2 可控社区 | `apps/api` 新增贡献、修订、评论、投票、收藏、关注、站内通知与治理。接入用户自助导出和注销，部署受限的审核界面。 | 受邀用户能发帖、编辑及举报。违规内容可隐藏并恢复，申诉可追溯。双击或重试仅生成一次投票或通知。同一账号不能读取其他人的收藏、草稿、邮箱或导出。 |
| B 扩展贡献和运营 | 在评估试点后加入 MathLive、精选和汇总、建议编辑、标签关注、邮件和更精细的审核队列。 | 手机用户可插入矩阵并回编。版主可汇总跨来源进展并保留引文。邮件可退订，队列可在预期吞吐下恢复。 |
| C 规模化 | 根据积压、检索效果和参与数据决定声望徽章、定向征集、独立搜索、外部 API 和公开数据探索。 | 每项先定义成功指标、当前瓶颈、维护负责人和退出条件。部署层扩展须有压测或恢复演练数据。 |

实施顺序按「访问边界 → 已发布卡与公式 → 小范围讨论 → 扩展治理」安排。产品负责人确认首批学科和规则，领域编辑核验卡片，后端负责人承担数据与身份边界，前端负责人承担公式输入与可访问性，运维负责人承担告警与恢复。小团队可一人兼任数项职责，审批及申诉仍按角色留痕。

## 9.1 发布前用例

- **公开数据。** 匿名、普通成员和审阅者分别访问每条入口。用金标准里的 `scored` 卡测试公开投影和索引。模拟审核与编辑同时提交、旧版本授权、下架后缓存仍存活。逐条核对原始陈述和证据链。

- **数学编辑。** 用至少两张真实卡覆盖长公式、矩阵和中文行内公式，验证粘贴、键盘撤销、浏览器回退、移动输入法和公式源码回读。使用安全测试数据检查 HTML 清理、异常公式和资源上限。

- **隐私。** 测试角色变更和撤销、跨账号访问、CSRF、过期会话、账户导出及注销。测试公开 API、日志、错误追踪、搜索、缓存和模型调用是否暴露私密字段。一次完整注销应能追踪每个存储面的结果。

- **任务和恢复。** 模拟上游限流、通知超时、worker 中断和重复领取，验证任务重试及副作用去重。以实际备份演练恢复，记录恢复点、时长和补偿步骤。

- **仓库验证。** 每批改动执行 `python scripts/validate_gold_set.py`、`python -m pytest`，并按改动补 PostgreSQL、权限和浏览器验收。Schema、来源、排序与契约变更同步更新相应规范与 ADR。[仓库验收规则](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/AGENTS.md) · [评估规范](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/10_EVALUATION_PLAN.md)

## 9.2 实施前待定事项

| 决策 | 方案默认值 | 定案依据 |
| - | - | - |
| 托管区域与身份服务 | 单区域托管容器、托管 PostgreSQL、受管理 OIDC | 目标用户访问质量、登录可用性、预算、数据位置和处理条件 |
| 首批主题与参与者 | 5–10 张已核验卡、邀请制参与 | 编辑覆盖的学科、文献充分性和版主可用时间 |
| 公开许可与数据保留 | 先用外链和原创解读，表列保留期作为试点起点 | 署名、下架、注销、许可兼容与实际运营要求 |
| 前端升级 | 先将原生 JS 模块化 | 公式控件、多页面状态、无障碍和团队维护成本 |
| 运维成本 | 分开记录 Web、数据库与备份、worker、身份、对象存储与网络流量和邮件 | 以试点人数、请求量和队列负载实测，批准月度预算后再承诺容量 |

本方案适合作为新增社区规范，与仓库的系统架构、交互规范、风险规范和运维手册互相引用。实施时按批次拆分变更，每个任务写清输入输出、目录、验收和回滚，基线设计文档保留作追溯。[系统架构](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/01_SYSTEM_ARCHITECTURE.md) · [用户体验](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/07_UX_AND_INTERACTION_SPEC.md) · [风险与隐私](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/09_RISK_AND_ASSURANCE.md) · [运维手册](https://github.com/WZAwza050801/ai_math_recommend/blob/9237b7af8a198e790167b7f37a1f6609e82dda71/docs/11_OPERATIONS_RUNBOOK.md)
