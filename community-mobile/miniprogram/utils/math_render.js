let parseLatex;
try {
  parseLatex = require('../vendor/math/adapter').default;
} catch (_) {
  // If bundled math assets cannot load, reading still shows the original text.
}

const ENTITIES = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#x27;': "'" };

function decodeNodeText(nodes) {
  for (const node of nodes) {
    if (node.type === 'text' && typeof node.text === 'string') {
      node.text = node.text.replace(/&(?:amp|lt|gt|quot|#x27);/g, (entity) => ENTITIES[entity]);
    }
    if (Array.isArray(node.children)) decodeNodeText(node.children);
  }
}

function renderFormula(source, display, budget, macros) {
  if (!parseLatex || typeof source !== 'string' || source.length > 10000 || (budget && budget.remaining <= 0)) return null;
  try {
    const nodes = parseLatex(source, {
      displayMode: display,
      throwOnError: true,
      throwError: true,
      trust: false,
      maxSize: 10,
      maxExpand: 1000,
      macros: macros || {},
      strict: 'ignore'
    });
    if (!Array.isArray(nodes) || !nodes.length) return null;
    decodeNodeText(nodes);
    const estimatedBytes = JSON.stringify(nodes).length * 3;
    if (estimatedBytes > 300000 || (budget && estimatedBytes > budget.remaining)) return null;
    if (budget) budget.remaining -= estimatedBytes;
    return nodes;
  } catch (_) {
    return null;
  }
}

function renderInlineText(source, budget) {
  const nodes = [];
  const pattern = /`(?:(?!\n\s*\n)[^`])+`|\\\(([\s\S]+?)\\\)/g;
  let cursor = 0;
  let rendered = 0;
  let match;
  while ((match = pattern.exec(source)) !== null) {
    if (match[1] === undefined) continue;
    const formula = renderFormula(match[1], false, budget);
    if (!formula) continue;
    if (match.index > cursor) nodes.push({ type: 'text', text: source.slice(cursor, match.index) });
    nodes.push(...formula);
    cursor = match.index + match[0].length;
    rendered += 1;
  }
  if (!rendered) return null;
  if (cursor < source.length) nodes.push({ type: 'text', text: source.slice(cursor) });
  return nodes;
}

module.exports = { renderFormula, renderInlineText };
