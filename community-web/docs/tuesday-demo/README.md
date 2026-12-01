# 周二汇报：本机私有演示

## 最新独立入口（本机，L184-GH）

当前桌面和 390px 宽度的逐步操作与只读核对见 [v6 私有演示脚本](v6-demo-guide.md)；下文“旧版演示”步骤只适用于对应的旧入口。

[https://127.0.0.5:18969/](https://127.0.0.5:18969/) 是新的 v6 私有演示，仅限本机回环，使用自签名证书；浏览器会提示证书不受信任。测试账号和随机密码在 `%LOCALAPPDATA%/MathCommunityDemo/L184-guarded-demo-v6/local-credentials.json`，不要转发。账号、数据、密码与 v2/v4 均独立；旧入口继续保留。

普通测试成员可在“已批准问题”阅读 **仅供演示的合成题** `OP-000001`，从题页发起子问题，经过站务审核后自动关联。活动演示中已保留四条标记“合成联验”的主题，其中两条含联验引用回复。研究审校者可访问受限候选，普通读者和站务不能读取候选；这不是逐对象授权或真实校园身份验收。独立原型通过 PostgreSQL 合成审校和发布该示例，不能把它当作真实数学审核或已批准种子。

在 `community-web` 按顺序启动：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/frozen-demo-v6-prototype-start.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/frozen-demo-v6-start.ps1
```

停止时按相反顺序运行 `frozen-demo-v6-stop.ps1`、`frozen-demo-v6-prototype-stop.ps1`。脚本核对实例与监听进程；数据库若还有其他连接则拒绝停止，均不重置数据。服务依赖 `_scratch/l184-web-frozen-v6`、`_scratch/l184-prototype-demo-v1` 和 `D:/l184-postgresql-isolated-v1/cluster-v39`，不要删除或覆盖。合成 PostgreSQL 在本机回环使用信任认证，仅用于此隔离演示，不可作为生产配置。

冻结全站回归 **1210 passed / 1 skipped**，重跑前后 2129 个文件摘要一致；[冻结记录](frozen-regression-v6-record.md)。实际 v6 的角色、投稿审核、自动关联及两种模拟视口回链见[联验结果](frozen-demo-v6-live-result.json)和[窄屏图](frozen-demo-v6-live-390.png)；随后完成[引用审核、通知与收藏关注联验](frozen-demo-v6-community-record.md)。两轮投稿和引用均需键盘回退。实际服务已停启并核对数据保留；[v6 数据独立副本治理联验](frozen-governance-v6-record.md)覆盖举报、限制、申诉及独立复核；真实设备、真实身份、候选逐对象授权、跨服务事务及正式部署仍未验收。原型依赖按具体版本记录，但并非带哈希的正式依赖锁。

## 上一独立入口（本机，L184-FU）

[https://127.0.0.4:18968/](https://127.0.0.4:18968/) 是独立的 v4 入口，仅限本机回环，使用自签名证书。随机测试密码及账号保存在 `%LOCALAPPDATA%/MathCommunityDemo/L184-guarded-demo-v4/local-credentials.json`，不要转发；测试角色与下面 v2 入口相同。它从已核验的 v53 恢复点新建四库，不含 v2 活动演示之后的修改，两个入口的账号、密码、会话和数据不互通。已有 v2 入口保留。

v4 使用包含本人附件导出、注销私人记录清理及研究候选缓存补充保护的冻结代码；独立锁定环境全量 **1150 passed、1 skipped**，2022 个源码和样例文件测试前后摘要一致。实际入口上的审校者、普通读者和站务角色 API，以及账号导出和注销说明页面已核对；Chrome 1100/390px 的跨账号遮挡和审校输入恢复通过：[结果](frozen-demo-v4-result.json)。[同代码独立副本](frozen-journey-v4-record.md)完成双视口研究到讨论及治理路径，部分提交需键盘回退。这不是 v4 活动数据写入、实体设备或正式身份验收。

在 `community-web` 执行 `powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/frozen-demo-v4-start.ps1` 启动；停止时把文件名换为 `frozen-demo-v4-stop.ps1`。两者会核对端口与进程归属，不重置数据；勿删除 `_scratch/l184-web-frozen-v4` 冻结环境。普通成员仍没有已批准的公开问题快照，不能读取候选；这不是公网或正式校园服务。

## 新版受限入口（本机，L184-FG）

新版地址为 [https://127.0.0.3:18967/](https://127.0.0.3:18967/)，仅本机回环、自签名证书；浏览器会提示证书不受信任。账号和随机密码位于 `%LOCALAPPDATA%/MathCommunityDemo/L184-guarded-demo-v2/local-credentials.json`，不要转发。账号角色与下文旧受限入口相同，但数据、密码及浏览器会话独立；审校和发帖会改变新版副本，不会同步到旧入口。

在 `community-web` 执行 `powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/frozen-demo-v2-start.ps1` 启动，或把文件名换成 `frozen-demo-v2-stop.ps1` 停止。脚本核对监听者；启动依赖 `_scratch/l184-web-frozen-v2` 的锁定环境，避免删除该快照。该快照网页全量 **1109 passed、1 skipped**，测试前后源码散列相同。新版角色 API 和 1100/390px Chrome 跨账号遮挡、审校输入恢复见[结果](frozen-demo-v2-result.json)；相同代码及 v53 数据的另一个独立副本完成[研究到讨论双视口联验](frozen-journey-record.md)，部分提交使用键盘回退。新版活动数据的写入路径、真实设备及身份仍待验证。

相同代码的另一个独立副本还完成[举报与独立申诉双视口联验](frozen-governance-record.md)，活动演示没有写入这些测试记录。

本入口启用默认关闭的实验角色保护，普通成员尚无已批准问题快照可读；它不是正式部署，已进入浏览器的内容不能由遮挡收回，其他页面和核权竞态仍有缺口。下文 `127.0.0.2:18966` 是保留的较早版本。

## 受限版本入口（本机）

新建的受限演示为 [https://127.0.0.2:18966/](https://127.0.0.2:18966/)，仅本机回环访问，使用自签名证书，浏览器会提示证书不受信任。测试邮箱与新生成的共用密码保存在 `%LOCALAPPDATA%/MathCommunityDemo/L184-guarded-demo-v1/local-credentials.json`；不要转发该文件。

`demo-reviewer` 和 `demo-author` 具有研究查看权限，可搜索题号 `op-2026-001622`、查看待审稿及发起讨论；`demo-staff` 可审核主题和回复，但不能读取候选问题；`demo-reader` 可阅读、关注、收藏和引用已公开讨论，例如 `/discussions/2`，不能访问候选问题页。可由审校者分享讨论链接。普通成员公开问题列表暂为空，手工写入公开讨论的内容不会自动保密。测试账号和演示意见不代表真实校园身份或数学批准。

停止和重启本入口分别在 `community-web` 执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/guarded-demo-stop.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/guarded-demo-start.ps1
```

它使用单独的四库副本、测试口令、冻结源码和地址，不与下方 127.0.0.1 入口共用浏览器 cookie。角色、证书和启动停止检查见[结果](guarded-demo-result.json)；[双视口流程回执](guarded-journey-v15-record.md)记录提交点击不稳定和键盘回退。此入口仍是实验性本机演示，不能用于正式师生账号或公网。

## 旧版演示（未启用角色保护）

这是从 L188 `verified-v53-after-card-parts` 四库备份建立的独立本机副本，供展示研究与社区流程。L188 已继续更新，该副本不会自动同步最新整理结果；最新数据和服务版本以 [L188 记录](../../OPEN_PROBLEM_L188.md) 为准。阅读稿和状态均待数学核对；演示账号、讨论和意见均是测试数据。**本入口不是学院多人内测或公开发布。**

## 打开与账号

1. 当前本机服务为 [研究问题筛选](https://127.0.0.1:18965/internal/problem-index)。如果服务未运行，在 `community-web` 运行 `powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/start.ps1`。如端口已被占用，脚本会停止，不修改占用进程。
2. 这是自签名测试证书，浏览器会显示证书警告；只在本人电脑打开 `127.0.0.1:18965`。不要将证书、测试账号或内部数据用于其他站点，也不要将回环服务改成公网监听。
3. 测试邮箱及随机生成的共用测试密码保存在 `%LOCALAPPDATA%/MathCommunityDemo/L184-tuesday-demo/active/local-credentials.json`。`demo-reviewer` 用于审校，`demo-reader` 用于引用和收藏，`demo-staff` 用于审核；其余账号用于身份边界检查。它们不是真实校园账号。
   演示进程不继承校园发信配置，注册接口返回不可用；不会用本机的邮件服务发送测试邮件。
4. 停止本车道服务：`powershell -NoProfile -ExecutionPolicy Bypass -File docs/tuesday-demo/stop.ps1`。脚本验证进程归属后才停止，不操作其他服务。重启不重置数据。

本机 390px 窄屏可用浏览器开发者工具模拟；手机无法直接访问电脑的回环地址。实际手机、可信证书和真实校园身份的联调需要另建安全环境。

## 演示流程

### 研究与审校

1. 登录审校账号，在研究筛选页按 `op-2026-001622` 查找，或用“几何”及 MSC `49` 尝试方向检索。部分中文别名尚不齐全，“多气泡”当前没有结果。
2. 打开问题，核对机器整理稿、原始陈述、研究库状态、论文及来源。标注的状态和机器稿不等于人工数学审核。
3. 选择“对照原文并参与审校”，检查原文和当前阅读稿；提交一条说明其为演示的意见。意见绑定原文哈希与稿件版本，示例中的既有意见也仅用于演示。
4. 回到问题页，选择“围绕这个问题发起讨论”，填入子问题并提交；切换站务账号，从审核入口通过。返回问题页可打开关联讨论。

### 社区与治理

1. 使用读者账号打开问题关联的讨论，选择关注专题和收藏讨论，引用第 1 楼并发表简短回复。该专题的回复默认待审核。
2. 切换站务账号，在回复审核中核对并通过；再切回读者或原主题作者，查看已公开楼层、原楼引用、通知、收藏与关注动态。
3. 演示撤下、权限变化和多账号隔离应使用新建的明确标记测试主题；撤下会改变当前演示副本的数据。附件、表情和编辑器的完整验收按用户指定顺序后续继续。
4. 在“我的 → 导出本人数据”重新输入当前测试账号密码，可下载当前账号范围内的 JSON，包含当前处理后的站内头像；符合资格的审校账号可导出本人研究意见。页面列出的附件、头像上传原件、历史版本等尚不包含，不能视为完整个人数据导出。

桌面浏览器实测了题号查找、审校、主题待审与站务通过；Chromium 桌面及 390px 视口分别走过引用回复、待审、站务通过、返回原楼，以及通知、收藏和关注动态。390px 只检查了研究问题和审校页面的宽度及阅读，没有重新完成研究审校和主题发布的全部步骤；不等同实体手机。

另在**独立恢复副本**开启实验性研究角色保护，并在 1100px / 390px 两种浏览器视口各走通题号查找、版本绑定意见、待审主题及引用回复审核、原楼与通知回跳、收藏和关注；该测试不改变上述活动服务。成员无法读取候选问题，由审校者提供公开讨论地址。两种宽度的提交按钮自动点击有时未触发事件，本次在确认未发出请求后用键盘激活继续；触屏与鼠标点击稳定性未通过。完整方法和限制见[受限路径回执](guarded-journey-v15-record.md)。

## 数据、备份及边界

- 原始四库副本：`%LOCALAPPDATA%/MathCommunityDemo/L184-tuesday-demo/verified-v53-source`；活动库：同目录下 `active`。已校验 12,786 个规范问题、16,250 张题卡，其中 2,462 张未归并。
- [5 条真实问题候选](seed-candidates.md) 已整理论文来源、许可线索和版本；这些都尚未获得公开批准，不能作为已完成审核的首批种子。
- `demo-backup-v1` 是关闭本车道服务后创建的四库顺序快照；`demo-restore-v1` 通过文件摘要、SQLite 完整性和源文关联检查，`demo-restore-probe-v1` 另用应用读取了恢复的问题、意见与已发表讨论。备份早于后续 API 引用回复。四个 SQLite 文件没有跨库原子快照，创建备份前必须暂停相关写入。
- 后续的 `demo-backup-v2`、`demo-restore-v2` 已再次停服务备份和验证，`demo-restore-probe-v2` 在独立副本验证问题、审校、关联主题及第 3、4 楼引用原楼；恢复库单独只读核对了 2,462 未归并题卡。脚本追加了该数量断言；这一断言使用已恢复库单独执行，原备份过程的其余检查已完整运行。四库仍是顺序快照，不能当作跨库原子事务。备份位于本机用户目录，不包含单独保存的演示凭据文件。
- 此校园模式阻止匿名、非校内和未验证账号进入内部页，但**已验证普通校内账号也能读取内部候选稿**；v53 实测普通成员可经问题 API 读到候选原文、经问题页和内部审校页读到待审稿，并经搜索 API 找到标题。[入口权限矩阵](research-access-matrix.json) 仅覆盖列出的路径和一个样本。不满足原方案公开层的成员/审校角色隔离，正式开放前须解决，不得把本地演示权限当作发布验收。
- 隔离角色实验 `PROBLEM_RESEARCH_ROLE_GUARD=1` 默认关闭，未加载到上述运行进程。合成测试覆盖候选、关联和撤权，并用只读 v53 恢复点的新副本核对了一张真实题卡：[检查脚本](research-role-v53.py)、[脱敏结果](research-role-v53.json)。此实验没有可用的公开批准快照，因此普通成员暂时看不到任何问题；它不替代逐对象权限或正式发布。浏览器仅在模拟校园反向代理的本机合成夹具上验过撤权，已发送到浏览器的数据不能靠隐藏页面收回。
- 独立工程 `ai_math_recommend` 的旧原型曾在临时库实测匿名可导入、抽取 `scored` 卡并自填审校身份。后续已增加默认拒绝、服务器角色和版本绑定实验，发布与匿名读取仍关闭；真实身份、对象权限和正式发布边界尚未验收。实验不改原始金标准或真实数据库，不能直接对外开放。详见 [验收表](acceptance.md)。
- 注销核对使用恢复副本的另一份临时拷贝，未注销当前演示账号：会话、邮箱验证令牌、待上传附件和当前头像字节清除，已发内容保留；邮箱、密码摘要、收藏和独立研究审校意见仍在。它不是全存储面的物理删除，备份及保留期限需另定。
- 治理联验也只在恢复点的临时副本执行：举报、原处理人回避、第二站务撤权拒绝及恢复权限后的申诉撤销均已检查，不会污染活动演示数据；这不是浏览器全流程或真实身份验收。注销和治理审计脚本运行完会验证路径并清理各自临时副本，保留的四库备份不受影响。
- 网站代码是共享工作区中的当前文件，而非可复原 Git 提交；测试版本与各项缺口记录在 [验收表](acceptance.md) 和 [L184 回执](../../ITERATION_L184.md)。
- 首次准备可在存在已核验来源备份且目标目录不存在时运行 `python docs/tuesday-demo/prepare.py BACKUP NEW_ACTIVE_DIR`（在 `community-web` 设置 `PYTHONPATH=.`）。此命令生成随机测试口令与自签名证书，不覆盖已有目录；需本机 Git OpenSSL。不要对现存活动库重新执行。
