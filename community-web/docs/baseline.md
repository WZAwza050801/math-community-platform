# W01 基线

2026-11-24，Windows 10.0.26200，工作目录 `D:\数学研究平台开发`。

| 命令 | 结果 |
| --- | --- |
| `python --version` | Python 3.13.1 |
| `uv --version` | uv 0.10.12 |
| `node --version` | v22.23.2 |
| `git --version` | git version 2.45.0.windows.1 |
| `flutter` / `docker` | 命令不存在 |
| `ANDROID_HOME` | 未设置 |
| SQLite | 3.45.3，FTS5 trigram 可用。两字查询不走 trigram，三字「同调群」可以命中 |

公开试样 `open_problem_db/public_export/sample_public_export_v0.jsonl` 有 20 行，字段没有 `canonical_uid`。这 20 条保持隔离，不猜测永久编号。演示编号 Q-A、Q-B、Q-OLD 只存在于合成夹具。

写入范围：`community-web/`、`community-mobile/`。不改 `community-design/research/` 和 `open_problem_db/`。

GitHub：账号 WZAwza050801 下已有 `math-open-problem-db` 等仓库。社区首版还没有远程仓库。
