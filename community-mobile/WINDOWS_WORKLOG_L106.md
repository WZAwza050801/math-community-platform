# L106 合成附件备份与旧版本回退演练

日期：2026-11-27。Windows、Python 3.12、uv 与项目锁文件；全部数据及旧版源码均为临时目录中的合成数据，不读写用户数据库或服务器。

## 做了什么

- 新增 `community-web/ops/rollback_rehearsal.py` 与 `test_rollback_rehearsal.py`：用当前站点创建合成图片回复、举报及独立申诉改分，SQLite 在线备份到独立库，再在恢复库核查图片字节、问题与来源、风评及快照后的变化。脚本不接受外部数据库路径。
- 从独立本地快照只读导出旧版 `f11716cf205f7b239d85b966755c24e76bc80c11` 到临时目录，以独立子进程和恢复副本运行旧代码；核验实际导入路径，避免误把当前代码当成旧代码。
- `community-web/ops/recovery.md` 补充复跑命令、风险和明确的演练边界。

## 实际结果

- 加载 `. .\enter-community-env.ps1` 后，在 `community-web` 执行 `uv run --locked python -m ops.rollback_rehearsal`：快照哈希 `ee33074b9d0680555e0a2b47f1c0069da03c0ad9e0780f583c012719bd237f90`，恢复副本哈希一致，`integrity_check=ok`，图片字节一致；来源仍指向 Q-A，总体状态保持 `pending_verification`。
- 快照后的合成回复只在原库可见；快照后撤下的图片在原库不可见，在未经对账的恢复副本中重新可见。演练只对已知的单条合成撤下做了对账；对账后当前版本和旧版本都隐藏该图片。这不构成真实论坛或生产环境的自动对账方案。
- 旧版净分 9 与当前版本相同，但个人风评只显示原扣分 -3，缺少当前复核后分值 -1；因此 `rollback_ready: false`。旧版显示兼容修复或其他经过授权的恢复方案仍待处理，不能直接用它服务当前数据。
- `uv run --locked pytest ops/test_rollback_rehearsal.py ops/test_recovery_rehearsal.py -q --tb=short`：2 passed，1 项既有依赖弃用警告。独立小型演练耗时 3.157 秒，不代表正式 RTO/RPO。

## 交接

真实论坛备份、受权附件、跨服务一致性、凭据恢复、所有快照后写入及预发布演练仍缺条件，W37 保持进行中。此次代码和本记录需要同步独立本地 Git 快照并校验；原工程、快照和服务器互不自动同步，未推送或部署。
