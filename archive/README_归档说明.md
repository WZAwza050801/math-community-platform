# 归档说明：2026-09-22 ~ 09-24 跑批期间中间产物

来源：项目根目录散落文件，2026-09-26 整理归档。

## 跑批监控日志（2026-09-23_24）
- `srv24c.txt ~ srv49c.txt`：PowerShell 远程检查 node01 服务器状态的输出捕获（UTF-16LE 编码），含论文抽取进度、错误统计、进程列表等。跑批期间人工巡检用，一次性。
- `scp17c.txt`、`syntax2*.txt`、`probemax*.txt`、`debug_empty.txt`、`enrich_*.txt`：enrich_cards.py 试验运行输出、max_tokens 探针、语法检查等调试探针。
- `_debug_2026-09-23/`：同日的 25 个调试捕获文件（dbinfo / shards_live / pc_status 等）。

价值：低。均为跑批期临时输出，关键结论已沉淀在
`open_problem_db/pilot/RUN_SUMMARY_2026-09-26.md` 与 `open_problem_db/HANDOVER_2026-09-26.md`。

## 部署包与缓存（2026-09-22）
- `deploy_opb.tar.gz`：当时部署到服务器的 open_problem_db 打包（部署已完成，服务器上有正式副本）。
- `opb_latex_cache.tar.gz`：LaTeX 全文缓存的传输包（本机 pilot/latex_cache 与服务器均已落盘）。

处置原则：保留不删。若确认服务器副本完好且不再需要回滚，可择期清理这两个 tar.gz（约 3.6 MB）。
