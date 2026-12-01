# 数学开放问题库 · 公开测试版

**生成日期**：2026-11-27
**用途**：dataset-first 策略的第一步——先把公开层数据集做成可浏览的静态页，投入内测收集反馈。不涉及账号、发帖、真实论坛。

## 包含什么

| 文件 | 说明 |
|---|---|
| `index.html` | **单文件测试站**，1.4 MB，数据已内嵌，双击即可打开，零外部依赖、零网络请求 |
| `public_view.jsonl` | 公开层数据（1,230 条，JSONL，便于程序处理） |
| `export_public_view.py` | 导出脚本，从主库按公开口径重新生成 JSONL |
| `data.js` | 独立数据文件（`window.OPEN_PROBLEMS`），供其他页面引用；单文件版已内嵌同样内容 |

页面功能：关键词搜索、期刊 / MSC 学科 / 年代 / 论文时点状态四维筛选、三种排序、展开全文、原文溯源链接、反馈暂存（localStorage）。

## 数据口径（红线，务必保持）

公开层 = **改写陈述（self_contained）+ 元数据 + 溯源链接**——遵循导师 2026-09-29 批复的 `v1_public_view.sql` 口径。

- ✅ 展示：canonical_uid、改写陈述、期刊、年份、MSC 主/次分类、论文时点状态文案、论文篇数、arXiv 溯源链接
- ⛔ 排除：`original_quote`（原文逐字摘录）、`quote_location`、内部质量字段（self_check / label_rationale / uncertainty_notes / flag_for_human / related_note）、未验证的 `current_status`、内部评分 Tier（ Bradley-Terry 结果未定稿）
- 默认只放 `label = 'real_open'` 且改写陈述 ≥100 字符、未标人工复核的问题；每个 canonical 问题只取一条代表陈述

**当前规模**：1,230 个规范问题（五刊 2000–2025：Inventiones 471 / Annals 394 / JAMS 200 / Acta 145 / IHÉS 20）。

页面上明确标注：状态为「论文发表时的表述」，当前状态未经验证，请勿作为学术引用依据。

## 如何重新导出

```bash
cd community-design/public-preview
python export_public_view.py                    # 默认 real_open 口径，覆盖 public_view.jsonl
python export_public_view.py --all              # 内部对比用：放开到全部 label
python export_public_view.py <db_path>          # 指定其他库（如 node01 同步下来的新库）
```

重新导出后需把 JSONL 重新内嵌进 `index.html`：

```python
from pathlib import Path
html = Path('index.html').read_text(encoding='utf-8')
rows = [l for l in Path('public_view.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
data = 'window.OPEN_PROBLEMS=[' + ','.join(rows) + '];'
import re
html = re.sub(r'<script>window\.OPEN_PROBLEMS=.*?;</script>', lambda _: '<script>'+data+'</script>', html, flags=re.S)
Path('index.html').write_text(html, encoding='utf-8')
```

## 反馈机制

内测版反馈先存浏览器 localStorage（键 `math-community-feedback`），不上传。正式版接入提交接口后替换 `index.html` 里 `#fb` 的点击处理即可。

## 分发方式

`index.html` 是单文件：可直接发送文件、放到任意静态托管、或挂载到项目域名下。发布前请确认：
1. 数据口径仍符合导师批复（不要混入内部字段）
2. 页面顶部内测声明保留
3. 若要对公众发布，先走 Zenodo + CC BY 数据集发布流程（dataset-first），社区层再公开
