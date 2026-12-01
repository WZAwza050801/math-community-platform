const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { renderFormula, renderInlineText } = require('../utils/math_render');
const { discussionView } = require('../utils/read_model');

test('renders valid formula nodes and preserves invalid and oversized source', () => {
  const valid = renderFormula('\\frac{1}{2}', false);
  assert.ok(Array.isArray(valid) && valid.length > 0);
  assert.match(JSON.stringify(valid), /katex/);
  assert.equal(renderFormula('\\badcommand{x}', true), null);
  assert.equal(renderFormula('x'.repeat(10001), true), null);
  const unsafe = JSON.stringify(renderFormula('\\href{javascript:alert(1)}{点击}', false));
  assert.ok(!unsafe.includes('javascript:alert(1)'));
});

test('symbols stay literal and oversized page render budget falls back', () => {
  const nodes = renderFormula('x<y', false);
  const text = [];
  const collect = (items) => items.forEach((item) => {
    if (item.type === 'text') text.push(item.text);
    if (item.children) collect(item.children);
  });
  collect(nodes);
  assert.ok(text.includes('<'));
  assert.equal(renderFormula('x+y', true, { remaining: 0 }), null);
});

test('missing rendering assets preserve original text path', () => {
  const source = fs.readFileSync(path.join(__dirname, '../utils/math_render.js'), 'utf8');
  const sandbox = { module: { exports: {} }, require: () => { throw new Error('asset unavailable'); } };
  vm.runInNewContext(source, sandbox);
  assert.equal(sandbox.module.exports.renderFormula('x+y', true), null);
  assert.equal(sandbox.module.exports.renderInlineText('原文 \\(x\\)'), null);
});

test('inline math preserves prose, money, code and unsupported source', () => {
  const source = '价格 $100，代码 `\\(x\\)`；公式 \\(y^2\\)，错误 \\(\\badcommand{x}\\)。';
  const nodes = renderInlineText(source);
  assert.ok(nodes && nodes.length > 0);
  const text = JSON.stringify(nodes);
  assert.match(text, /katex/);
  assert.ok(text.includes('$100') && text.includes('badcommand'));
  const view = discussionView({posts: [{postNumber: 3, sourceMarkdown: source + '\n\n$$z^2$$'}]});
  const blocks = view.posts[0].contentBlocks;
  assert.ok(blocks.some((block) => block.type === 'text' && block.nodes));
  assert.ok(blocks.some((block) => block.type === 'formula' && block.nodes && block.text === 'z^2'));
});

test('server blocks determine code and formula boundaries when supplied', () => {
  const post = {
    postNumber: 3,
    sourceMarkdown: '旧来源 $$wrong$$',
    blocks: [
      { type: 'paragraph', inlines: [{ type: 'text', text: '金额 $100，公式 ' }, { type: 'formula', text: 'x^2' },
        { type: 'link', text: '来源', href: '/sources/source-01' }] },
      { type: 'code', text: 'x^2' },
      { type: 'formula', display: true, text: 'y^2' }
    ]
  };
  const result = discussionView({ posts: [post] }).posts[0].contentBlocks;
  assert.equal(result.length, 3);
  assert.equal(result[1].type, 'code');
  assert.equal(result[1].text, 'x^2');
  assert.equal(result[2].text, 'y^2');
  assert.ok(result[0].nodes && result[2].nodes);
  assert.ok(result[0].text.includes('/sources/source-01'));
  assert.ok(!JSON.stringify(result).includes('wrong'));
});

test('unknown server blocks fall back to original text', () => {
  const result = discussionView({ posts: [{ postNumber: 3, sourceMarkdown: '保留原文 $$y^2$$',
    blocks: [{ type: 'new-kind', text: '不支持' }] }] }).posts[0].contentBlocks;
  assert.ok(result.some((block) => block.type === 'text' && block.text.includes('保留原文')));
  assert.ok(result.some((block) => block.type === 'formula' && block.text === 'y^2'));
});
