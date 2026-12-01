const { renderFormula } = require('./math_render');

// The archive stores source text, so preserve anything the renderer cannot safely interpret.
function problemMathBlocks(value) {
  const source = typeof value === 'string' ? value : '';
  if (source.length > 50000) return [{ type: 'text', text: source, nodes: null }];
  const pattern = /```[\s\S]*?```|`[^`\n]+`|\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([^\n]+?)\\\)|\$([^\s$](?:[^\n$]*?[^\s$])?)\$/g;
  const budget = { remaining: 300000 };
  const macros = { '\\R': '\\mathbb{R}', '\\RR': '\\mathbb{R}' };
  const blocks = [];
  let text = '', nodes = [], hasFormula = false, cursor = 0, count = 0, match;
  function appendText(value) { if (value) { text += value; nodes.push({ type: 'text', text: value }); } }
  function flush() {
    if (text || nodes.length) blocks.push({ type: 'text', text, nodes: hasFormula ? nodes : null });
    text = ''; nodes = []; hasFormula = false;
  }
  while (count < 150 && (match = pattern.exec(source)) !== null) {
    let backslashes = 0;
    for (let pos = match.index - 1; pos >= 0 && source[pos] === '\\'; pos--) backslashes++;
    if (backslashes % 2) continue;
    appendText(source.slice(cursor, match.index));
    const raw = match[0];
    if (raw[0] === '`') appendText(raw);
    else {
      count++;
      const display = match[1] !== undefined || match[2] !== undefined;
      const formula = match[1] !== undefined ? match[1] : match[2] !== undefined ? match[2] : match[3] !== undefined ? match[3] : match[4];
      const rendered = /\\S(?![A-Za-z])/.test(formula) ? null : renderFormula(formula, display, budget, macros);
      if (display) {
        flush();
        blocks.push({ type: 'formula', text: raw, nodes: rendered });
      } else if (rendered) {
        text += raw; nodes.push(...rendered); hasFormula = true;
      } else appendText(raw);
    }
    cursor = match.index + raw.length;
  }
  appendText(source.slice(cursor));
  flush();
  return blocks;
}

module.exports = { problemMathBlocks };
