const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const katex = require('../site_app/static/vendor/katex/katex.min.js');

function render(source) {
  const root = { textContent: source, replaceChildren(node) { this.output = node.children; } };
  const document = {
    querySelectorAll: () => [root],
    createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
    createTextNode: text => ({ textContent: text }),
    createElement: tag => ({ tag, className: '', textContent: '', classList: { add(value) { this.value = value; } } })
  };
  const window = { katex: { render(formula, node, options) {
    node.html = katex.renderToString(formula, options);
    node.formula = formula;
  } } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'), { document, window });
  return root.output;
}

test('archive formulas render while source and literal code remain available', () => {
  const nodes = render('On $\\R^n$, $x_1$ and \\(y^2\\). `$$not-math$$`\n$$\\begin{aligned}a&=b\\end{aligned}$$');
  const formulas = nodes.filter(node => node.formula);
  assert.deepEqual(formulas.map(node => node.formula), ['\\R^n', 'x_1', 'y^2', '\\begin{aligned}a&=b\\end{aligned}']);
  assert.ok(formulas[0].html.includes('mathbb'));
  assert.ok(nodes.some(node => node.textContent.includes('`$$not-math$$`')));
});

test('Unicode norm bars render as math while the formula source remains unchanged', () => {
  const source = '\u2016x\u2016_2';
  const formula = render('$' + source + '$').find(node => node.formula);
  assert.equal(formula.formula, source);
  assert.ok(formula.html.includes('<mi mathvariant="normal">∥</mi>'));
  assert.ok(formula.html.includes('<annotation encoding="application/x-tex">' + source + '</annotation>'));
});

test('Unicode norm bars before a text annotation render without changing the source', () => {
  const source = '\u2016x\u2016 + \\text{for } n=1';
  const formula = render('$' + source + '$').find(node => node.formula);
  assert.equal(formula.formula, source);
  assert.ok(formula.html.includes('<mi mathvariant="normal">∥</mi>'));
  assert.ok(formula.html.includes('<annotation encoding="application/x-tex">' + source + '</annotation>'));
});

test('ambiguous or invalid formulas fall back to original text', () => {
  const nodes = render('Sphere $\\S^n$, unknown $\\unknownxyz{x}$, escaped \\$4 and $unterminated');
  const failed = nodes.filter(node => node.classList && node.classList.value === 'problem-math-fallback');
  assert.deepEqual(failed.map(node => node.textContent), ['$\\S^n$', '$\\unknownxyz{x}$']);
  assert.ok(nodes.some(node => node.textContent.includes('\\$4 and $unterminated')));
});

test('source-backed title macros are scoped to their own root and preserve formula source', () => {
  const roots = [
    { textContent: String.raw`$\Homeo(\D)$`, dataset: { problemTitleMacros: JSON.stringify({ '\\Homeo': '\\mathrm{Homeo}', '\\D': '\\mathbb{D}' }) } },
    { textContent: String.raw`$\Homeo(\D)$` },
    { textContent: String.raw`$x$`, dataset: { problemTitleMacros: '{' } }
  ];
  for (const root of roots) root.replaceChildren = function(node) { this.output = node.children; };
  const document = {
    querySelectorAll: () => roots,
    createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
    createTextNode: text => ({ textContent: text }),
    createElement: tag => ({ tag, className: '', textContent: '', classList: { add(value) { this.value = value; } } })
  };
  const window = { katex: { render(formula, node, options) { node.html = katex.renderToString(formula, options); } } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'), { document, window });
  assert.ok(roots[0].output.some(x => x.html && x.html.includes('Homeo') && x.html.includes('annotation')));
  assert.ok(roots[1].output.some(x => x.classList && x.classList.value === 'problem-math-fallback'));
  assert.ok(roots[2].output.some(x => x.html && x.html.includes('katex')));
});

test('oversized and dangerous formulas never produce active html', () => {
  const nodes = render('$\\href{javascript:alert(1)}{bad}$');
  assert.ok(!nodes.some(node => node.html && node.html.includes('href="javascript:')));
  const long = render('$' + 'x'.repeat(10001) + '$');
  assert.equal(long.find(node => node.classList && node.classList.value).textContent.length, 10003);
});

test('structured content renders title, paragraph and display blocks with an explicitly declared sphere macro', () => {
  const warning = { hidden: true };
  const heading = { textContent: '', closest() { return section; }, replaceChildren(node) { this.output = node.children; } };
  const section = { classList: { add() {} }, querySelector(s) { return s === '#problem-statement' ? heading : warning; } };
  const root = { textContent: '<!-- problem-markdown-v1 -->\n<!-- math-macros: sphere -->\n## A title $\\R^n$\n\n### Case $k=2$\n\nA $\\S^n$, $\\S^n$ and $\\S^n \\subset \\R^{n+1}$.\n\n$$x^2$$',
    closest() { return section; }, replaceChildren(node) { this.output = node.children; } };
  const document = {
    querySelectorAll: () => [root],
    createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
    createTextNode: text => ({ textContent: text }),
    createElement: tag => ({ tag, className: '', textContent: '', classList: { add(value) { this.value = value; } },
      closest() { return null; }, replaceChildren(node) { this.children = node.children; } })
  };
  const window = { katex: { render(formula, node, options) { node.html = katex.renderToString(formula, options); node.formula = formula; } } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'), { document, window });
  assert.equal(heading.textContent, 'A title $\\R^n$');
  assert.ok(heading.output.some(node => node.formula === '\\R^n' && node.html.includes('katex')));
  const formulas = root.output.flatMap(block => block.children || []).filter(node => node.formula);
  assert.deepEqual(formulas.map(node => node.formula), ['k=2', '\\S^n', '\\S^n', '\\S^n \\subset \\R^{n+1}', 'x^2']);
  assert.ok(formulas.every(node => node.html.includes('katex')));
  assert.ok(formulas[1].html.includes('mathbb'));
  assert.equal(warning.hidden, true);
});

test('source macro preview is opt-in and can restore the original fallback', () => {
  const warning = { hidden: true };
  const section = { querySelector: () => warning };
  const root = { textContent: String.raw`$\L$`, closest: () => section,
    replaceChildren(node) { this.output = node.children; } };
  const button = { dataset: { sourceMacroPreview: JSON.stringify({ '\\L': '\\mathcal{L}' }) }, state: 'false',
    addEventListener(name, fn) { this.click = fn; }, getAttribute() { return this.state; },
    setAttribute(name, value) { this.state = value; } };
  const document = {
    querySelectorAll: () => [root],
    querySelector: s => s === '[data-source-macro-preview]' ? button : root,
    createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
    createTextNode: text => ({ textContent: text }),
    createElement: tag => ({ tag, className: '', textContent: '', classList: { add(value) { this.value = value; } } })
  };
  const window = { katex: { render(formula, node, options) { node.html = katex.renderToString(formula, options); } } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'), { document, window });
  assert.ok(root.output.some(x => x.classList && x.classList.value === 'problem-math-fallback'));
  button.click();
  assert.ok(root.output.some(x => x.html && x.html.includes('katex')));
  assert.equal(button.state, 'true');
  button.click();
  assert.ok(root.output.some(x => x.classList && x.classList.value === 'problem-math-fallback'));
  assert.equal(button.state, 'false');
});

test('a failed formula in an auxiliary source container reveals its own warning', () => {
  const warning = { hidden: true };
  const container = { querySelector: selector => selector === '[data-math-warning]' ? warning : null };
  const root = { textContent: String.raw`Source $\unknownxyz{x}$`,
    closest: selector => selector === '[data-math-warning-container]' ? container : null,
    replaceChildren(node) { this.output = node.children; } };
  const document = {
    querySelectorAll: () => [root],
    createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
    createTextNode: text => ({ textContent: text }),
    createElement: tag => ({ tag, className: '', textContent: '', classList: { add(value) { this.value = value; } } })
  };
  const window = { katex: { render(formula, node, options) { node.html = katex.renderToString(formula, options); } } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'), { document, window });
  assert.equal(warning.hidden, false);
  assert.ok(root.output.some(node => node.classList && node.classList.value === 'problem-math-fallback'));
});

test('unclosed possible math delimiters warn while code and escaped currency stay literal', () => {
  function warningFor(source) {
    const warning = { hidden: true };
    const section = { querySelector: () => warning };
    const root = { textContent: source, closest: () => section, replaceChildren(node) { this.output = node.children; } };
    const document = {
      querySelectorAll: () => [root],
      createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
      createTextNode: text => ({ textContent: text }),
      createElement: tag => ({ tag, className: '', textContent: '', classList: { add(value) { this.value = value; } } })
    };
    const window = { katex: { render(formula, node, options) { node.html = katex.renderToString(formula, options); } } };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'), { document, window });
    return { warning: !warning.hidden, sourcePreserved: root.output.map(node => node.textContent || '').join('').includes(source) };
  }
  for (const source of [String.raw`Open $x`, String.raw`Open \(x`, String.raw`Open \[x`, 'Open $$x']) {
    const result = warningFor(source);
    assert.equal(result.warning, true, source);
    assert.equal(result.sourcePreserved, true, source);
  }
  assert.equal(warningFor(String.raw`Literal \$3 and code ` + '`$unclosed`').warning, false);
});
