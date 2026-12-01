# 服务器运维控制台（2026-09-30 由根 pilot/ 更名）

> 完整整理纪要见 `open_problem_db/REORG_2026-09-30.md`；命名规则见 `open_problem_db/NAMING_CONVENTION.md`；
> 全部数据资产清单见 `open_problem_db/ASSET_REGISTRY_2026-09-30.md`。
> 本目录是 **实验室服务器（ssh 别名 node01）的运维控制台**，不是数据管线目录——数据管线在
> `open_problem_db/pilot/`。

## 当前文件

| 文件 | 用途 |
|---|---|
| `lanes_0929.json` | 服务器车道注册表副本（服务器上有权威版，改之前先 diff） |
| `api_lanes_0929.json` | 9/29 API 车道探测结论（各模型端点与密钥编组状态，密钥编组全称见密钥台账） |
| `ops_watchdog.py` | 车道守护（服务器 cron */10 运行的是服务器侧副本） |
| `ops_board.py` | 一屏看板（连服务器只读） |

## 子目录

- `attic/2026-09-30/` — 归档的 175 个一次性脚本/日志/源码包，见 `MANIFEST.md`
- `scratch/`（今后）— 一次性脚本放这里，命名 `MMDD_用途.py`，当班归档

## 两个易混目录的分工

1. `D:\数学研究平台开发\服务器运维\` — **本目录**：服务器运维（看板/守护/注册表）
2. `D:\数学研究平台开发\open_problem_db\pilot\` — 本地数据管线（抽取/难度/归一/影响力脚本）
   + 与服务器同名脚本的双端镜像（scp 前必须 diff）
