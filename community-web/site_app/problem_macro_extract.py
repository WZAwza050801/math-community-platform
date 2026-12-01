"""Conservatively find zero-argument notation definitions in cached source preambles."""
import hashlib
import json
import re
import sys
from pathlib import Path

ARXIV = re.compile(r'(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?\Z', re.I)
MACRO = re.compile(r'\\[A-Za-z]+\Z')
BODY = r'\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol)\{[A-Za-z]+\}|\\operatorname\{[A-Za-z]+\}'


def normalize_body(body):
    body = body.strip()
    # Braces enclosing the complete definition do not change these font commands.
    while body.startswith('{') and body.endswith('}'):
        depth = 0
        for i, char in enumerate(body):
            depth += (char == '{') - (char == '}')
            if depth == 0 and i < len(body) - 1:
                return None
        if depth:
            return None
        body = body[1:-1].strip()
    if body.startswith('\\ensuremath{') and body.endswith('}'):
        return normalize_body(body[len('\\ensuremath{'):-1])
    match = re.fullmatch(r'(\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol|operatorname))\s*(?:\{([A-Za-z]+)\}|([A-Za-z]))', body)
    return match.group(1) + '{' + (match.group(2) or match.group(3)) + '}' if match else None


def extract(text, names):
    if text.count('\\documentclass') != 1 or text.count('\\begin{document}') != 1:
        return {}
    preamble = text.split('\\begin{document}', 1)[0]
    lines = [line for line in preamble.splitlines() if not line.lstrip().startswith('%')]
    all_lines = [line for line in text.splitlines() if not line.lstrip().startswith('%')]
    result = {}
    for name in names:
        if not MACRO.fullmatch(name):
            continue
        n = re.escape(name)
        # Detect all declarations of this macro, including unsupported redefinitions.
        declarations = re.compile(r'^\s*\\(?:newcommand|renewcommand|providecommand|def|DeclareMathOperator)\*?\s*(?:\{\s*' + n + r'\s*\}|' + n + r'(?![A-Za-z]))')
        matching = [line for line in lines if declarations.search(line)]
        if len(matching) != 1 or sum(bool(declarations.search(line)) for line in all_lines) != 1:
            continue
        line = matching[0]
        definition = re.fullmatch(r'\s*\\(?:newcommand|providecommand|def)\*?\s*(?:\{\s*' + n + r'\s*\}|' + n + r'(?![A-Za-z]))\s*\{\s*(.*?)\s*\}\s*(?:%.*)?', line)
        operator = re.fullmatch(r'\s*\\DeclareMathOperator\*?\s*\{\s*' + n + r'\s*\}\s*\{\s*([A-Za-z]+)\s*\}\s*(?:%.*)?', line)
        if definition and normalize_body(definition.group(1)):
            result[name] = normalize_body(definition.group(1))
        elif operator and not line.lstrip().startswith('\\DeclareMathOperator*'):
            result[name] = '\\operatorname{' + operator.group(1) + '}'
    return result


def main():
    cache = Path('/home/user/Wholeworks/wanganan/math_openproblem/pilot/latex_cache')
    requests = json.load(sys.stdin)
    output = []
    for request in requests:
        arxiv = request.get('arxiv', '')
        if not ARXIV.fullmatch(arxiv):
            continue
        basename = re.sub(r'v\d+$', '', arxiv).replace('/', '_') + '.tex'
        path = cache / basename
        if not path.is_file():
            continue
        raw = path.read_bytes()
        found = extract(raw.decode('utf-8', errors='replace'), request.get('macros', []))
        if found:
            output.append({'uid': request['uid'], 'arxiv': arxiv, 'macros': found,
                           'source_sha256': hashlib.sha256(raw).hexdigest()})
    json.dump(output, sys.stdout, ensure_ascii=True)


if __name__ == '__main__':
    main()
