"""Inspect the existing markdown-it block table tokens without changing data."""
from markdown_it import MarkdownIt

source = '| 中文 | 公式 |\n| :--- | ---: |\n| a\\|b | \\(x+1\\) |\n| `c\\|d` | **重点** |\n'
parser = MarkdownIt('commonmark', {'html': False}).enable('table')
tokens = []
parser.block.parse(source, parser, {}, tokens)
for token in tokens:
    print(token.type, token.level, token.map, repr(token.content), token.attrs)
