"""Extract a deliberately narrow class of unambiguous source-paper macros.

The result is only candidate evidence. Callers must bind it to the exact paper,
problem source and revision, and check the shipped renderer before applying it.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

from site_app.problem_macro_extract import normalize_body

STATIC_SYMBOLS = frozenset('alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega partial infty rightarrow leftarrow leftrightarrow emptyset varnothing'.split())
DEPENDENCY_NATIVE = frozenset('overline bar hat widehat tilde widetilde vec check dot mathbb mathcal mathfrak mathrm mathbf boldsymbol mathscr operatorname'.split()) | STATIC_SYMBOLS
_MACRO = r'\\[A-Za-z]+'
# Official source archives show that these cached files had active input
# commands removed.  A cache without those inputs cannot prove macro meanings.
KNOWN_INCOMPLETE_SOURCE_HASHES = {
    'b04ae689eaa0ea1568ee8799cbc6e53bedfed97d7cceffe6f127f1e76e11cddf',
    'b2ef361ae92564293cfa4db66b0085851b8e71552ceb6feb0d37720e15de8e80',
    'fc62235bebed42588746a53350985b15e3b8cfd87e3d2a48809d068624c28025',
}
_SCRIPT_ATOM = r'(?:\\[A-Za-z]+|[A-Za-z0-9]|\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol)\s*\{\s*[A-Za-z]+\s*\})'
DEPENDENCY_FORMS = tuple(re.compile(pattern) for pattern in (
    _MACRO,
    r'\\(?:overline|bar|hat|widehat|tilde|widetilde|vec|check|dot)\s*(?:\{\s*' + _MACRO + r'\s*\}|' + _MACRO + r')',
    _MACRO + r'\s*[_^]\s*(?:\{\s*' + _SCRIPT_ATOM + r'\s*\}|' + _SCRIPT_ATOM + r')',
    r'\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol)\s*\{\s*[A-Za-z]+\s*\}\s*[_^]\s*(?:\{\s*' + _MACRO + r'\s*\}|' + _MACRO + r')',
    r'\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol)\s*\{\s*[A-Za-z]\s*[_^]\s*(?:\{\s*' + _MACRO + r'\s*\}|' + _MACRO + r')\s*\}',
))


def _static_body(body: str, declared: Counter) -> str | None:
    """Accept only a short, source-exact expression built from known zero-argument notation."""
    raw = body.strip()
    value = raw
    grouped = False
    while value.startswith('{') and value.endswith('}'):
        depth = 0
        for i, char in enumerate(value):
            depth += (char == '{') - (char == '}')
            if depth == 0 and i < len(value) - 1:
                break
        else:
            if depth == 0:
                grouped = True
                value = value[1:-1].strip()
                continue
        break
    used = set(re.findall(r'\\[A-Za-z]+', value))
    if any(declared[name] for name in used):
        return None
    single = re.fullmatch(r'\\([A-Za-z]+)', value)
    if single and single.group(1) in STATIC_SYMBOLS:
        return raw
    if grouped and re.fullmatch(r'[A-Za-z]+', value):
        return raw
    if re.fullmatch(r'\\(?:textup|textnormal)\s*\{\s*[A-Za-z]+\s*\}', value):
        return raw
    if grouped and re.fullmatch(r'\\(?:cal|textbf|rm|sf|bf)\s+[A-Za-z]+', value):
        return raw
    if re.fullmatch(r'\\mathscr\s*\{\s*[A-Za-z]+\s*\}', value):
        return raw
    if re.fullmatch(r'\\(?:bar|overline|hat|tilde|widetilde|widehat|vec|check)\s*(?:\{\s*[A-Za-z]\s*\}|[A-Za-z]|\\partial)', value):
        return raw
    font = r'\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol)\s*\{\s*[A-Za-z]\s*\}'
    if re.fullmatch(font + r'\s*[_^]\s*(?:\{\s*' + font + r'\s*\}|' + font + r')', value):
        return raw
    if re.fullmatch(r'\\(?:overline|bar|widetilde|widehat)\s*\{\s*\\(?:mathcal|mathbb|mathfrak|mathrm|mathbf|boldsymbol)\s*\{\s*[A-Za-z]+\s*\}\s*\}', value):
        return raw
    if re.fullmatch(r'\\mathop\s*\{\s*\\mathrm\s*\{\s*[A-Za-z]+\s*\}\s*\}', value):
        return raw
    return None


def _without_comments(text: str) -> str:
    out, index = [], 0
    while index < len(text):
        if text[index] == '%':
            slashes, pos = 0, index - 1
            while pos >= 0 and text[pos] == '\\':
                slashes += 1
                pos -= 1
            if slashes % 2 == 0:
                end = text.find('\n', index)
                if end < 0:
                    break
                index = end
                continue
        out.append(text[index])
        index += 1
    return ''.join(out)


def _body(text: str, start: int) -> str | None:
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != '{':
        return None
    depth, pos = 0, start
    while pos < len(text):
        if text[pos] == '\\' and pos + 1 < len(text) and text[pos + 1] in '{}\\':
            pos += 2
            continue
        if text[pos] == '{':
            depth += 1
        elif text[pos] == '}':
            depth -= 1
            if depth == 0:
                return text[start + 1:pos]
        pos += 1
    return None


def _declarations(text: str, aliases: set[str]) -> list[dict]:
    commands = '|'.join(re.escape(x) for x in sorted(
        {'newcommand', 'renewcommand', 'providecommand', 'def', 'gdef', 'edef', 'xdef',
         'DeclareMathOperator', 'DeclareRobustCommand', 'let'} | aliases,
        key=len, reverse=True))
    regex = re.compile(r'\\(?P<kind>' + commands + r')(?![A-Za-z])(?P<star>\*)?\s*'
                       r'(?:\{\s*(?P<braced>\\[A-Za-z]+)\s*\}|(?P<bare>\\[A-Za-z]+)(?![A-Za-z]))')
    return [{'name': m.group('braced') or m.group('bare'), 'kind': m.group('kind'),
             'star': bool(m.group('star')), 'body': _body(text, m.end()), 'pos': m.start()}
            for m in regex.finditer(text)]


def _global_positions(text: str, positions: set[int]) -> set[int]:
    result, depth, pos = set(), 0, 0
    while pos < len(text):
        if pos in positions and depth == 0:
            result.add(pos)
        if text[pos] == '\\' and pos + 1 < len(text) and text[pos + 1] in '{}\\':
            pos += 2
            continue
        if text[pos] == '{':
            depth += 1
        elif text[pos] == '}':
            depth -= 1
        pos += 1
    return result


def _last_effective_package(preamble: str, declarations: list[dict]) -> int:
    """Only disregard a visibly redundant, unoptioned graphicx load.

    Refuse the exception when package-loading machinery could have been changed,
    when any load is indirect, or when options make its behavior uncertain.
    """
    commands = list(re.finditer(r'\\(?:usepackage|RequirePackage)(?![A-Za-z])', preamble))
    last = commands[-1].start() if commands else -1
    if (len(commands) < 2 or any(m.group() != r'\usepackage' for m in commands)
            or re.search(r'\\(?:let|makeatletter|PassOptionsToPackage)(?![A-Za-z])|\\@', preamble)
            or any(item['name'] in (r'\usepackage', r'\RequirePackage') for item in declarations)):
        return last
    pattern = re.compile(r'\\usepackage\s*(?P<options>\[[^\[\]]*\])?\s*\{(?P<names>[A-Za-z0-9_,\-\s]+)\}')
    loads = list(pattern.finditer(preamble))
    if [m.start() for m in loads] != [m.start() for m in commands]:
        return last
    if _global_positions(preamble, {m.start() for m in loads}) != {m.start() for m in loads}:
        return last
    final = loads[-1]
    if final.group('options') or final.group('names').strip() != 'graphicx':
        return last
    previous = [m for m in loads[:-1] if 'graphicx' in [x.strip() for x in m.group('names').split(',')]]
    if not previous or any(m.group('options') for m in previous):
        return last
    return loads[-2].start()


def extract_definitions(text: str) -> dict[str, str]:
    active = _without_comments(text)
    fingerprint = hashlib.sha256('\n'.join(active.splitlines()).encode('utf-8')).hexdigest()
    if fingerprint in KNOWN_INCOMPLETE_SOURCE_HASHES:
        return {}
    if active.count('\\documentclass') != 1 or active.count('\\begin{document}') != 1:
        return {}
    if re.search(r'\\(?:input|include|InputIfFileExists|subfile|csname|expandafter|AtBeginDocument|AtEndPreamble|catcode|scantokens|futurelet|aftergroup)(?![A-Za-z])', active):
        return {}
    preamble_end = active.index('\\begin{document}')
    preamble = active[:preamble_end]
    # Conditional TeX requires evaluation of the document build, which this scanner does not do.
    if re.search(r'\\(?:if[A-Za-z]*|unless|else|fi)(?![A-Za-z])', preamble):
        return {}
    standard = _declarations(active, set())
    last_package = _last_effective_package(preamble, standard)
    # The meaning of declaration aliases is no longer reliable if a paper
    # changes any of the declaration primitives themselves.
    if any(item['name'] in {'\\newcommand', '\\renewcommand', '\\providecommand',
                            '\\def', '\\gdef', '\\edef', '\\xdef', '\\let', '\\DeclareMathOperator'}
           for item in standard):
        return {}
    counts = Counter(item['name'] for item in standard)
    global_standard = _global_positions(active, {item['pos'] for item in standard})
    if re.search(r'\\let\s*\\[A-Za-z]+\s*=?\s*\\(?:newcommand|renewcommand|providecommand|def)(?![A-Za-z])', active):
        return {}
    if any(item['body'] and item['body'].strip() not in ('\\newcommand', '\\renewcommand')
           and re.search(r'\\(?:newcommand|renewcommand|providecommand|def|gdef|edef|xdef)(?![A-Za-z])', item['body'])
           for item in standard if item['pos'] < preamble_end):
        return {}
    possible_aliases = {item['name'][1:] for item in standard
                        if item['body'] is not None and item['body'].strip() in ('\\newcommand', '\\renewcommand')}
    if possible_aliases:
        alias_pattern = '|'.join(re.escape(name) for name in sorted(possible_aliases, key=len, reverse=True))
        if re.search(r'\\let\s*\\[A-Za-z]+\s*=?\s*\\(?:' + alias_pattern + r')(?![A-Za-z])', active):
            return {}
    aliases = {item['name'][1:] for item in standard
               if item['pos'] < preamble_end and item['pos'] > last_package and item['pos'] in global_standard and item['kind'] == 'newcommand'
               and item['body'] is not None and item['body'].strip() == '\\newcommand'
               and counts[item['name']] == 1}
    declarations = _declarations(active, possible_aliases)
    counts = Counter(item['name'] for item in declarations)
    aliases = {name for name in aliases if counts['\\' + name] == 1}
    # Some papers first alias newcommand, then use it to alias the operator
    # declaration command. Accept only a unique, global, ordered chain.
    alias_positions = {item['name'][1:]: item['pos'] for item in standard if item['name'][1:] in aliases}
    declaration_positions = _global_positions(active, {item['pos'] for item in declarations})
    operator_aliases = {}
    for item in declarations:
        if (item['body'] is None or item['body'].strip() != r'\DeclareMathOperator'
                or item['kind'] not in ({'newcommand'} | aliases)
                or item['pos'] >= preamble_end or item['pos'] <= last_package
                or item['pos'] not in declaration_positions or counts[item['name']] != 1
                or (item['kind'] in aliases and item['pos'] <= alias_positions[item['kind']])):
            continue
        operator_aliases[item['name'][1:]] = item['pos']
    if operator_aliases:
        pattern = '|'.join(re.escape(name) for name in sorted(operator_aliases, key=len, reverse=True))
        if re.search(r'\\let\s*\\[A-Za-z]+\s*=?\s*\\(?:' + pattern + r')(?![A-Za-z])', active):
            return {}
        declarations = _declarations(active, possible_aliases | set(operator_aliases))
        counts = Counter(item['name'] for item in declarations)
        operator_aliases = {name: pos for name, pos in operator_aliases.items() if counts['\\' + name] == 1}
        for name, definition_pos in list(operator_aliases.items()):
            definition_name_pos = active.find('\\' + name, definition_pos)
            recognized = {definition_name_pos} | {item['pos'] for item in declarations if item['kind'] == name}
            references = {m.start() for m in re.finditer(r'\\' + re.escape(name) + r'(?![A-Za-z])', active)}
            if references != recognized:
                del operator_aliases[name]
        if operator_aliases:
            recognized = {item['pos'] for item in declarations if item['kind'] == 'DeclareMathOperator'}
            recognized.update(active.find(r'\DeclareMathOperator', pos) for pos in operator_aliases.values())
            references = {m.start() for m in re.finditer(r'\\DeclareMathOperator(?![A-Za-z])', active)}
            if references != recognized:
                return {}
    if counts[r'\DeclareMathOperator']:
        return {}
    if any('\\' + name in counts for name in ('mathbb', 'mathcal', 'mathfrak', 'mathrm', 'mathbf',
                                                'boldsymbol', 'operatorname', 'bar', 'perp', 'cal', 'textbf')):
        return {}
    global_declarations = _global_positions(active, {item['pos'] for item in declarations})
    font_aliases = {}
    for item in declarations:
        body = item['body']
        if (item['pos'] >= preamble_end or item['pos'] <= last_package or item['pos'] not in global_declarations
                or item['kind'] not in {'newcommand', 'def'} | aliases or counts[item['name']] != 1 or body is None):
            continue
        font = re.fullmatch(r'\s*(\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol))\s*', body)
        if font:
            font_aliases[item['name']] = font.group(1)
    direct, compound = {}, {}
    for item in declarations:
        name, kind, body = item['name'], item['kind'], item['body']
        if (item['pos'] >= preamble_end or item['pos'] not in global_declarations
                or item['pos'] < last_package or counts[name] != 1 or body is None):
            continue
        # The renderer deliberately rejects ambiguous \S. Accept its sphere meaning
        # only when this paper explicitly and uniquely redefines it to mathbb S.
        sphere_redefinition = (kind == 'renewcommand' and name == r'\S'
                               and normalize_body(body) == r'\mathbb{S}')
        if kind in operator_aliases and item['pos'] <= operator_aliases[kind]:
            continue
        if kind not in {'newcommand', 'def', 'DeclareMathOperator'} | aliases | set(operator_aliases) and not sphere_redefinition:
            continue
        if kind == 'DeclareMathOperator' or kind in operator_aliases:
            if item['star'] or not re.fullmatch(r'[A-Za-z]+', body.strip()):
                continue
            normalized = '\\operatorname{' + body.strip() + '}'
        else:
            normalized = normalize_body(body)
        if not normalized and font_aliases:
            expanded = re.sub(r'\\[A-Za-z]+', lambda match: font_aliases.get(match.group(), match.group()), body)
            normalized = normalize_body(expanded)
        if normalized:
            direct[name] = '{' + normalized + '}'
            continue
        static = _static_body(body, counts)
        if static:
            direct[name] = '{' + static + '}'
            continue
        star = re.fullmatch(r'\s*(\\(?:mathbb|mathcal|mathfrak|mathrm|mathbf|boldsymbol))\s*\{([A-Za-z]+)\}\s*\^\s*(?:\*|\{\s*\*\s*\})\s*', body)
        if star:
            direct[name] = '{' + star.group(1) + '{' + star.group(2) + '}^*}'
            continue
        perpendicular = re.fullmatch(r'\s*\{\s*\\bar\s*(\\[A-Za-z]+)\s*\}\s*\^\s*\\perp\s*', body)
        if perpendicular:
            compound[name] = perpendicular.group(1)
    for name, dependency in compound.items():
        if dependency in direct and dependency != name:
            direct[name] = '{{\\bar' + direct[dependency] + '}^\\perp}'
    pending = [item for item in declarations if item['name'] not in direct and item['body'] is not None
               and item['pos'] < preamble_end and item['pos'] > last_package and item['pos'] in global_declarations
               and counts[item['name']] == 1 and item['kind'] in {'newcommand', 'def'} | aliases]
    # Resolve only simple math atoms; never infer the meaning of unknown dependencies.
    for _ in range(8):
        changed = False
        for item in pending:
            name, body = item['name'], item['body'].strip()
            if name in direct or len(body) > 512 or not any(pattern.fullmatch(body) for pattern in DEPENDENCY_FORMS):
                continue
            refs = set(re.findall(_MACRO, body))
            natives = {ref for ref in refs if ref[1:] in DEPENDENCY_NATIVE}
            dependencies = refs - natives
            if (not dependencies or name in dependencies or any(counts[ref] for ref in natives)
                    or any(ref not in direct for ref in dependencies)):
                continue
            expanded = re.sub(_MACRO, lambda match: direct.get(match.group(), match.group()), body)
            if len(expanded) > 2048:
                continue
            direct[name] = '{' + expanded + '}'
            changed = True
        if not changed:
            break
    # An alias of a unary command must remain ungrouped: the next token in
    # the formula is its argument. Do not use such aliases as atomic
    # dependencies when resolving other definitions.
    unary_commands = frozenset('underline mathcal mathbb mathfrak mathrm mathbf boldsymbol operatorname tilde bar widetilde overline widehat hat vec check dot'.split())
    for item in declarations:
        name, body = item['name'], item['body']
        if (item['pos'] >= preamble_end or item['pos'] <= last_package or item['pos'] not in global_declarations
                or counts[name] != 1 or item['kind'] not in {'newcommand', 'def'} | aliases or body is None):
            continue
        match = re.fullmatch(r'\s*\\([A-Za-z]+)\s*', body)
        if match and match.group(1) in unary_commands and not counts['\\' + match.group(1)]:
            direct[name] = '\\' + match.group(1)
    return direct
