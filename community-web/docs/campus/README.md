# Mathesis 校园版开发与验收指南

首批 74 项提交的变更索引保留在本目录，后续功能见下方的专题文档。源码包含校园阅读、成员协作、权限审查及发布流程。公开检出可通过合成数据运行回归测试。真实题库、账号、笔记和运行配置由部署方单独保管。

[整合验收](../trial-integration-20261218.md) · [部署与恢复](../../ops/staging/README.md) · [试读批次检查](../campus-deployment.md) · [首批变更索引](changes.md)

## 后续功能

- [发布历史与回滚](release-history.md) 说明发布员如何比较版本、确认某题回滚，以及如何查询操作记录。
- [题库质量与审校进度](bank-progress.md) 说明各项指标的分母、当前稿计票和按条件查看清单的方式。
- [审校排期与分配](reviewer-workload.md) 查看主审负担、设置截止日、确认转交，按方向分配待认领题目。
- [首页与移动阅读](mobile-reading.md) 核对章节导航、公式滚动、键盘操作和减少动画设置。
- [新闻讨论、发现与订阅](news-community.md) 跟踪文章和讨论的可见性、收藏、分享、排序及站内提醒。
- [试读批次续接](audit-continuation.md) 核验批次顺序、题目标识和内容摘要，保留原审校状态。
- [新闻邮件与投递审计](news-delivery.md) 配置即时通知和每日摘要，验证预览、试发和失败重试。

## 在开发机上验证

从 `community-web` 目录开始。使用 Python 3.12、uv、Node.js 22 或更新的兼容版本、npm 和本机 Chrome。准备独立测试目录，不要继承内测服的数据库、邮件或授权环境变量。

```sh
uv sync --locked --python 3.12
npm ci --prefix frontend/codemirror --ignore-scripts --no-audit --no-fund
uv run --locked --with playwright==1.59.0 python -B -m pytest -q -p no:cacheprovider -ra
node --test tests/*.cjs tests/*.mjs frontend/codemirror/intelligence.test.mjs
```

PowerShell 可将测试文件先收集成数组，再交给 Node.js。

```powershell
$checks = Get-ChildItem -Path ./tests/* -File -Include *.cjs,*.mjs
node --test $checks.FullName frontend/codemirror/intelligence.test.mjs
```

`fixtures/sample_public_export_v0.jsonl` 是 20 条合成数据，用于验收外部题卡字段和排除内部规范编号。浏览器用例需要额外的 Playwright，只有主依赖时应核对跳过清单。修改编辑器源文件后，在 `frontend/codemirror` 中运行 `npm run build` 并检查生成资源与许可证。

## 模块与检查入口

| 模块 | 代码入口 | 回归重点 |
| --- | --- | --- |
| 访问控制与阅读 | [校园入口](../../site_app/internal_archive.py)、[目录](../../site_app/campus_library.py)、[阅读版本](../../site_app/trial_editions.py) | 验证来源、登录回跳、访问角色和版本摘要。未授权的接口请求不得返回受限数据。 |
| 新闻与资料 | [学术资料](../../site_app/academic_identity.py)、[欢迎邮件](../../site_app/welcome_mail.py)、[新闻同步](../../scripts/campus_news_sync.py) | 校园邮箱域、个人字段可见性、ORCID 验证状态和邮箱验证后的发送队列。 |
| 社交与分享 | [好友](../../site_app/campus_friends.py)、[分享入口](../../site_app/campus_sharing.py)、[记录与访问](../../site_app/share_center.py) | 屏蔽、解除好友、退出空间、过期、撤销、个人历史隔离及登录回跳。 |
| 协作空间 | [空间](../../site_app/campus_spaces.py)、[协作](../../site_app/space_collaboration.py)、[实时文档](../../site_app/space_document.py)、[白板](../../site_app/space_live_board.py) | 两个账号并发编辑、断线恢复、成员变更、白板历史与导出、附件读取。 |
| 公式和代码 | [编辑器](../../frontend/codemirror/)、[视觉编辑测试](../../tests/test_editor_visual.cjs) | 检查中文输入法、选区、撤销、公式预览、语法诊断和补全。 |
| 专家审校 | [工作台](../../site_app/expert_review.py)、[批处理](../../site_app/expert_batch.py)、[状态变更](../../site_app/expert_actions.py) | 批次预览与确认一致、版本冲突、复核意见、回退与禁止越权。 |
| 正式批准 | [复核](../../site_app/peer_review.py)、[发布](../../site_app/publication.py)、[通知](../../site_app/publication_notifications.py) | 四人分工、单题确认、当前权限、稿件摘要和主库版本均须一致。 |

## 数据层次

本批次的试读目标为 1090 道，包含 200 道已有阅读版本、865 道新增题和 25 道候选题。这三类的分组依据为试读索引中的 `existing`、`added` 和 `candidate`。题号是跨模块关联键。阅读版本、试读稿、审校草稿与投票按版本分开保存。试读题量不代表专家已批准的题量。分享入口随当前阅读版本选择，显式打开原稿时应保留原稿参数。

新建测试环境时先验证封闭的小样本，再在授权的隔离环境中核对完整清单。复用 [分享权限测试](../../tests/test_share_center.py) 和 [专家审校测试](../../tests/test_expert_review.py) 中的临时用户与数据库夹具。全量验收时按题号验证题卡、目标页和返回分享按钮，分别核对当前版、试读稿和原稿。测试账号和邮件不可指向真实接收人。

## 审校和批准入库

| 操作入口 | 预期结果 |
| --- | --- |
| `/staff/question-bank` | 按状态查看题目。批量操作先预览，最多 25 条，提交时重新核对快照及权限。 |
| `/staff/expert-review`、`/staff/review-tasks` | 主审认领或接收分派，核对原始来源、量词、符号、定义、前置知识、示例与进展日期。存稿后检查差异并送审。 |
| `/staff/peer-review` | 两名非主审人员分别检查同一版送审稿。每人对该版本只提交一次意见。退回后按修订稿重新核验。 |
| `/staff/publication` | 发布员核对来源、审校内容、版本差异和两份复核记录。逐题确认，提交时再次校验。 |

状态流转为 `open → editing → review → ready → released`。退回进入 `returned`。`archive_editor` 和 `archive_publisher` 分别承担审校、批准职责。主审、两名复核人和发布员必须为四个不同账号。送审稿、票据、账号资格或主库版本变化时，应重新打开页面核对。验收用例见 [批处理](../../tests/test_expert_batch.py)、[个人任务](../../tests/test_reviewer_tasks.py)、[多人复核](../../tests/test_peer_review.py) 和 [最终批准](../../tests/test_publication.py)。

## 身份与通信边界

- `identity_admin` 管理资质审核人员。`identity_reviewer` 负责初审，`identity_approver` 负责独立批准。公开资料、学校邮箱控制权、ORCID 身份、专家资质与题库操作权限分别验证。用户自填的 ORCID 不显示为已授权。
- 按公开范围生成个人名片。普通链接沿用原页面权限。限时链接支持指定好友、空间成员及适用内容的校内成员。有效期可以选择 1 小时、24 小时、7 天或 30 天。发送人在 `/account/shares` 查看、撤销链接及删除记录。
- 笔记分享需明确确认已保存版本，并限制为指定对象。版本变化后旧链接失效。空间和文档的链接不授予成员资格。通用访客预览不包含受限内容。
- 微信和 QQ 可能无法自动获取校园网预览，用户可发送导出的图片。图片包含可读信息，下载后无法撤回。手机系统分享依赖浏览器能力，拒绝或不支持时可改用复制链接。
- 研究空间支持任务、证明步骤、成员提及、群聊、协作文档、白板、附件、日程和纪要。至少用两个临时会话检查不同步、撤权、重新登录和恢复网络后的场景。

## 交付检查

1. 使用干净的工作树和锁定依赖执行上面的测试，记录失败及跳过原因。共享浏览器测试必须绑定本机隔离地址。
2. 扫描本次范围内所有历史文件版本和提交元数据。排除真实环境配置、会话材料、用户记录、数据库、快照、真实导出以及含私有网址的截图。
3. 将候选分支与主分支比较，确认变更范围。若主分支或候选代码已变化，在合并前重新判断是否需要集成测试。
4. 仓库合并和实际内容发布为独立操作。服务换版按部署手册验证备份、恢复、权限和版本一致性，题目发布遵循上述审校流程。
