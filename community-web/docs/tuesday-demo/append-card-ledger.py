"""Append per-card status from the project book and progress ledger once."""
from pathlib import Path
import re

project = Path(__file__).resolve().parents[3]
out = project / 'community-web/docs/tuesday-demo/acceptance.md'
book = Path(r'C:\Users\31168\.codex\visualizations\2026\11\28\01a221e4-394c-73d1-ad7f-a3b8a4b8c4de\CC98-web-iteration-plan.md')
text = out.read_text(encoding='utf-8')
if '<!-- generated-card-ledger -->' in text:
    raise SystemExit('Card ledger already exists; update it deliberately instead of duplicating it')
rows = []
for line in book.read_text(encoding='utf-8').splitlines():
    if not re.match(r'^\| 未核实 \| W[0-7]-\d\d ', line):
        continue
    cells = [x.strip() for x in line.strip().strip('|').split('|')]
    label, acceptance = cells[1], cells[4]
    card = label.split()[0]
    if card.startswith('W3-') and card not in {'W3-01', 'W3-02'}:
        result, remaining = '部分；已有阶段证据', '依用户顺序暂缓编辑器；真机、旧库和跨端见差距表。'
    elif card in {'W1-03', 'W1-05', 'W1-07'}:
        result, remaining = '部分；既有隔离回执', '新闻回链或真实设备等前置待验。'
    elif card.startswith('W5-'):
        result, remaining = '部分；既有隔离回执', '真实身份、设备及相应状态和跨端需补验。'
    elif card.startswith('W7-'):
        result, remaining = '部分；性能及链路已有前置实测', '升级、回退、真机、逐项前置及最终对账未全部通过。'
    else:
        result, remaining = '既有回执记为阶段完成', '本轮完整私有演示及正式发布条件仍需整体复验。'
    evidence = '[编辑器差距表](../editor-gap-matrix.md)' if card.startswith('W3-') else '[逐卡回执](../../ITERATION_L184.md)'
    if card == 'W7-03':
        evidence += '、[发帖性能](../worklog/l184/research-post-performance-results.md)'
    rows.append(f'| {label} | {acceptance} | {result} | 见对应回执，自动测试与浏览器范围不同 | {evidence} | {remaining} |')
if len(rows) < 50:
    raise SystemExit(f'Unexpected project-book card count: {len(rows)}')
text += '\n<!-- generated-card-ledger -->\n\n| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |\n| --- | --- | --- | --- | --- | --- |\n'
text += '\n'.join(rows)
text += '\n\n## 进度总表的 W01–W40（另一套编号）\n\n以下仅转录总表状态，不把其旧日期或阶段结论当作本轮最终验收。对应证据和实际环境以总表原行及其链接为准。\n\n'
text += '| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |\n| --- | --- | --- | --- | --- | --- |\n'
progress = (project / '社区项目进度总表.md').read_text(encoding='utf-8')
ledger_rows = []
for line in progress.splitlines():
    if not re.match(r'^\| W\d\d \|', line):
        continue
    cells = [x.strip() for x in line.strip().strip('|').split('|')]
    if len(cells) < 4:
        continue
    identifier, task, status, detail = cells[:4]
    ledger_rows.append(f'| {identifier} | {task} | 总表原状态 {status} | 见总表该行及对应回执 | [进度总表](../../../社区项目进度总表.md) | {detail} |')
if len(ledger_rows) != 40:
    raise SystemExit(f'Unexpected W01–W40 card count: {len(ledger_rows)}')
text += '\n'.join(ledger_rows)
text += ('\n\n## 当前结论\n\n私有演示：研究审校到讨论审核及社区引用通知已有分段证据，'
         '并非桌面和实体手机两条全路径全部验收。原方案：A0 公共读取边界、真实种子、导出、'
         '跨端和若干 W7 门槛尚未通过。正式开放：不具备条件；需要真实身份、授权、公开边界、'
         '受信证书、设备验收及安全恢复方案。\n')
out.write_text(text, encoding='utf-8')
print(f'Appended {len(rows)} project-book cards and {len(ledger_rows)} progress cards')
