# L184-HQ 当前网页冻结回归

2026-12-01，按用户要求中断并交接。目的为验证当前 `community-web` 的固定副本，不是部署或完整 W7 验收。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W7-HQ 依赖恢复 | 固定源码和公开样例，在独立环境按锁文件恢复 | 首次离线恢复失败：共享 uv 缓存缺失 `pluggy-1.7.0.dist-info/METADATA`；未修补共享缓存。重新核对副本与源后，使用新建独立缓存联网按锁文件恢复成功 | Windows，Python 3.12.13，uv 0.10.12 | [首次日志](../../../_scratch/l184-web-frozen-hq/setup.log)、[重试日志](../../../_scratch/l184-web-frozen-hq/setup-retry.log) | 离线恢复仍未通过；记录恢复方式不是完全离线 |
| W7-HQ 全量测试 | 在固定副本运行全套 pytest，检查测试前后副本及样例 | 预检 2 passed / 1 skipped；全套测试应用户要求中断，日志达到 90% 后仍有输出，但无最终汇总、结果文件或测试后摘要，不能算全量通过 | 新建虚拟环境、D 盘隔离临时目录、公开样例副本 | [预检](../../../_scratch/l184-web-frozen-hq/preflight-retry.log)、[中断日志](../../../_scratch/l184-web-frozen-hq/pytest-retry.log)、[测试前清单](../../../_scratch/l184-web-frozen-hq/manifest-before.json) | 用户恢复任务后，重新核对源码、环境及样例并从头运行完整回归；保留本次日志，不能覆盖当作成功 |

副本包括 `site_app`、`tests`、`scripts`、`fixtures`、`news_operator`、`ops`、`docs`、`pyproject.toml`、`uv.lock` 及同级公开样例；排除虚拟环境和缓存。重试脚本在首次复制后创建，重试前比对源树时仅排除它；本回执及验收表在测试启动后更新，不在本次快照内。最终结果检查的是测试副本及其样例副本，不能据此断言原工作区在测试期间没有变化。

停止时确认 HQ 运行器及 pytest 进程均已退出。现有运行器拒绝覆盖已有快照、重试目录和日志；恢复时应保留这些证据，采用新的独立路径，不要直接再次运行同一路径重试脚本。

运行器：[首次](frozen-current-hq-run.py) SHA-256 `E9B29164788D14EB277AF0AE523A3C017C8FF11B7C65FF9C4796AF282662F47B`；[重试](frozen-current-hq-retry.py) SHA-256 `FD471BF8E96299398F60908BF61A4998331BBE5E7ED2E373DB29FE5201915C66`。测试前清单 SHA-256 `FC544BF74106344DF325749E0CED4AB768F7038800BCCB634C6193FCC0AACC63`；样例副本 SHA-256 `1E7DD51D6121F3FB92253FDBD59281CD80FEDA81430765C191011A51CB5EA5A1`。

此回归不改变活动 v6，也不证明真实身份、真机、两条完整私有演示或安全回退通过。安全回退仍不批准，见 [撤权实验](rollback-revocation-hh-record.md)。
