"""Create small representative files for the isolated browser attachment checks."""
from pathlib import Path

from docx import Document
from reportlab.pdfgen import canvas

output = Path(__file__).parent / 'samples'
output.mkdir(exist_ok=True)

document = Document()
document.add_heading('证明草稿：紧性与连续性', 0)
document.add_paragraph('设函数 f 在紧集 K 上连续。下面记录一个简短的证明草稿。')
document.add_paragraph('For every x in K, f(x) ≤ sup {f(y): y ∈ K}.')
table = document.add_table(rows=2, cols=2)
table.cell(0, 0).text = '假设'
table.cell(0, 1).text = '结论'
table.cell(1, 0).text = 'K 为紧集'
table.cell(1, 1).text = '连续函数取得最大值'
document.save(output / 'proof-sample.docx')
assert '证明草稿' in Document(output / 'proof-sample.docx').paragraphs[0].text

(output / 'proof-sample.tex').write_text(r'''\documentclass{article}
\usepackage{amsmath}
\begin{document}
% 中文注释：积分公式
For $x \in [0,1]$, consider
\[
  \int_0^1 x^2\,dx = \frac{1}{3}.
\]
\end{document}
''', encoding='utf-8')

pdf = canvas.Canvas(str(output / 'proof-sample.pdf'))
pdf.drawString(72, 760, 'Proof sample: integral from 0 to 1 of x^2 dx = 1/3')
pdf.save()
