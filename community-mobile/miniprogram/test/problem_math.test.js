const test = require('node:test');
const assert = require('node:assert/strict');
const { problemMathBlocks } = require('../utils/problem_math');
const { problemView } = require('../utils/read_model');

test('problem reading renders archive formulas and preserves ambiguous or invalid input', () => {
  const source = String.raw`On $\R^n$, $x_1$ and \(y^2\). $$\frac{a}{b}$$ Sphere $\S^n$.`;
  const blocks = problemMathBlocks(source);
  assert.ok(blocks[0].nodes && blocks[0].nodes.length > 2);
  assert.equal(blocks[1].type, 'formula');
  assert.ok(blocks[1].nodes && blocks[1].nodes.length);
  assert.ok(blocks[2].text.includes(String.raw`$\S^n$`));
  assert.equal(problemView({ statement: source, sources: [], discussions: [], events: [] }).item.statement, source);
});

test('code, escaped dollars and unsupported formulas remain source text', () => {
  const source = String.raw`Code ` + '`$x$`' + String.raw` and \$4 and $\unknowncommand{x}$.`;
  const blocks = problemMathBlocks(source);
  assert.equal(blocks.map(x => x.text).join(''), source);
  assert.equal(blocks[0].nodes, null);
});
