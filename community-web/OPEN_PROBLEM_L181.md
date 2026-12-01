# L181：问题库本机内部索引

2026-11-28。此站用于本机研究和核对，包含未确认开放、已解决、非命题和需要人工复核的记录，不是面向公众的发布版本。

## 数据和范围

- 以只读方式从 `node01:/home/user/Wholeworks/wanganan/math_openproblem/pilot/db.sqlite3` 制作 SQLite 一致性快照；服务器原库没有写入。快照保留原库全部表，`integrity_check` 为 `ok`。
- 私有原始快照：`%LOCALAPPDATA%/MathCommunityDemo/L181-internal-research/research-snapshot.sqlite`；SHA-256 `8385fe34f470b28ec25e5f424f4f2ab6dccc1d20bc39a2c63474f4e86229f29b`。该文件含内部数据与原始材料，不应提交、公开或分发。
- 网站投影：同目录 `internal-index-v3.sqlite`，保留 12,786 个规范问题、16,250 张题卡、18,585 条状态事件和 12,968 条网站来源记录。对原快照逐项对比，规范编号、题卡编号及规范关联、代表题卡关联、状态事件均无差异；外键检查通过。全库原始表在快照中，但不是每一张原始表和每个字段都已接入页面。
- 规范问题以原库代表题卡为正文，不依靠语义猜测拆段或判定猜想；保存正文和公式原文。网站默认状态为待核，详情另列来源中的原始分类、论文时点状态、复核标记及事件。原索引状态并非独立事实核验。
- 2,462 张题卡在来源库没有规范编号，其中 2,069 张来自 UnsolvedMath；保留来源和 CC BY 4.0 署名信息。原库 33 个规范问题为 blocked，均保留用于内部核对，不能据此当作已批准公开的开放问题。
- 交叉索引包含 68 条未归并题卡与已有规范问题的比较线索，其中 13 张题卡有 `same` 线索；个别题卡有多个候选或相互矛盾的判断。页面展示线索及目标，未自动合并，也未回写原库。

## 公式和来源核对

对全部规范问题代表正文运行现有 KaTeX 解析器：852 条至少出现一次源码回退，共 3,683 处回退；这些数字不等于公式错误数量，原因包括源论文自定义宏及不受当前解析器支持的写法。源码始终保留。

按照代表题卡论文索引，检查服务器已有的论文 LaTeX 缓存，提取来源中单一定义、范围保守的简单字体宏候选：64 篇论文对应 194 个规范问题，共 283 个候选定义。详情页中可查看来源证据并主动启用预览，默认不启用、可恢复原文；候选不构成数学正确性或人工审核证明。测试样例 `/problems/op-2026-000012` 启用后，回退从 3 处变成 2 处。

## 本机访问和启动

当前回环服务：`http://127.0.0.1:18781/problems`；所有题卡 `/internal/cards`；未归并题卡 `/internal/cards?unlinked=1`。只允许回环客户端和本机 Host，响应不缓存。本机网页不等于小程序或其他设备已接入，也不等于部署到校园或互联网服务器。

需要重启时，在 `community-web` 目录使用 PowerShell：

```powershell
$env:SITE_ENV = 'test'
$env:DEMO_FIXTURES = '0'
$env:COMMUNITY_DB = "$env:LOCALAPPDATA/MathCommunityDemo/L181-internal-research/internal-index-v3.sqlite"
$env:PUBLIC_ORIGIN = 'http://127.0.0.1:18781'
python -m uvicorn site_app.internal_archive:app --host 127.0.0.1 --port 18781
```

构建器为 `site_app/internal_archive_builder.py`，入口为 `site_app/internal_archive.py`。构建器不覆盖已有目标；完整快照与可重建的网站投影分开。不得将内部快照替换现有用户库。

## 验证

- 对真实索引 API 遍历 256 页，共 12,786 个唯一规范编号；检查末页、题卡查询、来源链接、关联线索及非本机 Host 拒绝。
- 实际浏览器检查索引、未归并题卡、来源以及宏候选开关；390px 题卡页页面宽度为 390px。既有详情页的排版与 KaTeX 流程继续使用项目组件。
- 问题库专项及页面相关 Python 测试 16 项通过；公式 JavaScript 测试 5 项通过。扩展回归中 `tests/test_math_web.py::test_multiline_inline_code_and_separate_paragraph_formulas` 未通过；它覆盖并行编辑器工作的正文解析，本车道未修改该解析器。微信小程序真机、面向其他设备的部署和对外发布范围尚未验收。
