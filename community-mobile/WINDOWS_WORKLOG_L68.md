# L68 本机合成恢复演练

日期：2026-11-27。Windows、Python 3.12、uv 锁定依赖；只使用临时 SQLite 和合成账号、内容。

- 新增 `community-web/ops/recovery_rehearsal.py`：独立创建演示数据库，用 SQLite 在线备份和空库恢复，检查数据库校验、同题同楼、撤下楼层、风评净分及恢复点后的新增回复。脚本不接受用户数据库路径；工作在独立子进程，结束后释放 Windows 文件句柄并清理临时目录。
- 新增 `community-web/ops/test_recovery_rehearsal.py` 和 `community-web/ops/recovery.md`，记录复跑命令、实际校验和、时间及限制。
- `uv run --locked python -m ops.recovery_rehearsal` 成功：快照和恢复副本哈希一致、完整性 ok；Q-A 待核验，102#3 可见、102#11 撤下，净分 9 一致；原站快照后新增的回复在恢复副本缺失。进程内合成恢复与核查 0.141 秒，不代表生产 RTO。
- `uv run --locked pytest ops/test_recovery_rehearsal.py -q`：1 passed。新增测试先因缺实现失败；开发时发现 Windows 数据库句柄延迟释放，改为子进程结束后清理。完整网站测试结果见车道；第三方 TestClient 发出依赖弃用警告。

未验证论坛原生备份、附件权限、正式预发布环境、旧应用版本回退、密钥恢复及跨服务 RPO/RTO；W37 仍为部分完成。脚本和记录需同步至独立本地 Git 快照；服务器和原演示进程未改。
