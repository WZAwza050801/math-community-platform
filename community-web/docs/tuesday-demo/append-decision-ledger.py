"""Append the 45 migration decisions and 11 follow-up conditions once."""
from pathlib import Path
import re

project = Path(__file__).resolve().parents[3]
book = Path(r'C:\Users\31168\.codex\visualizations\2026\11\28\01a221e4-394c-73d1-ad7f-a3b8a4b8c4de\CC98-web-iteration-plan.md')
output = project / 'community-web/docs/tuesday-demo/acceptance.md'
amendment = project / 'community-web/DECISION_AMENDMENT_2026-11-28.md'
text = output.read_text(encoding='utf-8')
if '<!-- decision-ledger -->' in text:
    raise SystemExit('Decision ledger already exists')
lines = book.read_text(encoding='utf-8').splitlines()
amended = {}
for line in amendment.read_text(encoding='utf-8').splitlines():
    match = re.match(r'^\| ([ABC]\d\d)\s+[^|]*\|', line)
    if match:
        cells = [part.strip() for part in line.strip().strip('|').split('|')]
        if len(cells) >= 4:
            amended[match.group(1)] = cells[2] + '；' + cells[3]
mapping = {}
for line in lines:
    match = re.match(r'^\| ((?:[ABC]\d\d)(?:、[ABC]\d\d)*) \| (.+?) \|$', line)
    if match:
        for item in match.group(1).split('、'):
            mapping[item] = match.group(2)
decision_rows = []
for line in lines[:100]:
    match = re.match(r'^\| ([ABC]\d\d) (.+?) \| (.+?) \| (.+?) \|$', line)
    if not match:
        continue
    key, title, original, condition = match.groups()
    decision = amended.get(key, original)
    target = mapping.get(key, '见原项目书')
    if key in {'B11', 'B13', 'B14'}:
        status = '本轮用户要求的附件／媒体／回复可见已有阶段证据；完整扩展和最终验收未完成。'
    elif 'W8' in decision:
        status = '基础能力见对应 W0–W7 回执；W8 扩展本轮不作为已通过。'
    else:
        status = '见对应卡的阶段回执；本轮未对该条完整重新验收。'
    decision_rows.append(f'| {key} {title} | {condition} | {status} | {target}；具体环境见回执 | '
                         f'[修订决定](../../DECISION_AMENDMENT_2026-11-28.md)、[网页回执](../../ITERATION_L184.md) | '
                         f'现行决定：{decision}。 |')
follow_rows = []
for line in lines:
    match = re.match(r'^\| (D\d\d) \| (.+?) \| (.+?) \|$', line)
    if not match:
        continue
    key, task, condition = match.groups()
    actual = ('回复后可见本轮有阶段实现；其他限制类型与完整跨端验收未完成。' if key == 'D01'
              else '纳入后续 W8，未在本轮视为已通过。')
    follow_rows.append(f'| {key} {task} | {condition} | {actual} | 见对应记录 | '
                       '[修订决定](../../DECISION_AMENDMENT_2026-11-28.md) | 原先的进入条件继续有效。 |')
if len(decision_rows) != 45 or len(follow_rows) != 11:
    raise SystemExit(f'Unexpected decision counts: {len(decision_rows)}, {len(follow_rows)}')
header = '| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |\n| --- | --- | --- | --- | --- | --- |\n'
text += ('\n<!-- decision-ledger -->\n\n## 45 条迁移决定与 11 条重新进入条件\n\n'
         '本表保留项目书原始验收要求，同时以修订记录和用户随后明确的编辑器范围为准；'
         '逐项状态保守标注，W8 全量扩展另期处理。\n\n' + header + '\n'.join(decision_rows) +
         '\n\n' + header + '\n'.join(follow_rows) + '\n')
output.write_text(text, encoding='utf-8')
print('Appended 45 migration decisions and 11 follow-up conditions')
