# v6 冻结回归与独立演示准备

- v5 首次复制时，并行 L188 的两个测试和一个脚本发生变化，最终摘要核对拒绝该副本；未用于测试或部署。
- v6 复制和全量摘要核对通过；首次以系统 Python 3.13 离线恢复依赖时缺少对应 Pillow 缓存，未改变锁文件。使用项目 Python 3.12 继续恢复，预检 **2 passed / 1 skipped**。
- 第一次全站测试 **1208 passed / 1 skipped / 1 failed / 1 error**，两个失败均为 C 盘临时目录 SQLite 报告磁盘已满；在 D 盘新建隔离临时目录单独复测两项 **2 passed**。未删除用户临时文件。
- 同一份摘要未变的 v6 副本以 D 盘临时目录重跑全站：**1210 passed / 1 skipped**，一条依赖弃用提示；2129 个源码和样例文件测试前后摘要一致。结果见 `_scratch/l184-web-frozen-v6/result-rerun.json`，原失败及重跑日志分别为 `pytest.log`、`pytest-rerun.log`。两次结果均保留。
- 独立 v6 社区和原型服务使用新账号、复制数据、专用 `cluster-v39` 与合成公开题。原型代码 138 个文件在复制前后摘要一致，依赖版本记录在 `_scratch/l184-prototype-demo-v1/requirements-frozen-v2.txt`，启动时重新比较；原型依赖清单并非带哈希的正式锁。
- 原型准备第一次合成库试跑时，将成功的 HTTP 201 错判为失败；修正后在第二个新空库通过。v6 启动器门禁验证待测试、失败和代码改动均拒绝；实际角色与双视口写入结果见 [回执](frozen-demo-v6-live-result.json)。两条合成联验主题留在 v6；停启后检查其关联仍在，旧 v2/v4 监听进程保持不变。
- 研究与引用完整链路另在真实 PostgreSQL 原型的隔离合成库通过，见 [发布联验](public-catalog-record.md)。v6 活动服务的完整引用回复路径未再次写入联验。所有视口均为 Chrome 无头模拟，不是实体手机。
