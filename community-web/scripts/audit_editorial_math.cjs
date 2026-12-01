// Exercise the shipped renderer and bundled KaTeX on JSONL draft records.
const fs = require('fs');
const readline = require('readline');
const vm = require('vm');
const path = require('path');
const katex = require('../site_app/static/vendor/katex/katex.min.js');
const script = new vm.Script(fs.readFileSync(path.join(__dirname, '../site_app/static/problem-math.js'), 'utf8'));

function audit(text) {
  // HTML parsing normalizes carriage returns and replaces NUL before the renderer sees textContent.
  text = text.replace(/\r\n?/g, '\n').replace(/\u0000/g, '\ufffd');
  const warning = { hidden: true };
  let heading;
  const section = { classList: { add() {} }, querySelector(s) { return s === '#problem-statement' ? heading : warning; } };
  const make = () => ({ textContent: '', children: [], classList: { value: '', add(value) { this.value = value; } },
    closest() { return section; }, replaceChildren(node) { this.children = node.children; } });
  heading = make();
  const root = make(); root.textContent = text;
  let rendered = 0;
  const reasons = [];
  const control_formulas = [];
  const observed_formulas = [];
  const inline_formulas = [];
  const document = { querySelectorAll: () => [root], createDocumentFragment: () => ({ children: [], append(node) { this.children.push(node); } }),
    createTextNode: value => ({ textContent: value, children: [] }), createElement: () => make() };
  const window = { katex: { render(formula, node, options) { observed_formulas.push(formula); if (!options.displayMode) inline_formulas.push(formula); if (/[\t\r]/.test(formula)) control_formulas.push(formula); try { katex.renderToString(formula, options); rendered++; } catch (error) { reasons.push(String(error.message || error)); throw error; } } } };
  script.runInNewContext({ document, window });
  function failures(node) { return (node.classList && node.classList.value === 'problem-math-fallback' ? [node.textContent] : []).concat(...(node.children || []).map(failures)); }
  const errors = failures(root).concat(failures(heading));
  return { rendered, fallbacks: errors.length, warning: !warning.hidden, errors, reasons, control_formulas, observed_formulas, inline_formulas };
}

const lines = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
lines.on('line', line => {
  try { const row = JSON.parse(line); process.stdout.write(JSON.stringify({ uid: row.uid, revision: row.revision, ...audit(row.markdown) }) + '\n'); }
  catch (_) { process.stdout.write(JSON.stringify({ error: 'invalid_record' }) + '\n'); }
});
