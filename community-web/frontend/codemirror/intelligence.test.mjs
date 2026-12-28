import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {analyze} from './analysis.js';
import {suggest} from './suggest.js';

const katex = createRequire(import.meta.url)('../../site_app/static/vendor/katex/katex.min.js');
const check = (text, mode='markdown') => analyze(text, mode, katex);
const fence = (lang, code) => '```'+lang+'\n'+code+'\n```';
const tokens = (text, result) => result.marks.map(([a,b]) => text.slice(a,b));

test('Markdown and code boundaries do not turn literals into equations', () => {
  const text = '正文 `$\\bad$` 以及 \\$5\n'+fence('python', 'msg = "$\\\\bad$"')+
    '\n~~~other\n$\\nope$\n~~~\n    $\\alsoUnknown$\n行内 \\(x^2\\) 与 $x+1$。';
  assert.deepEqual(check(text).diagnostics, []);
  assert.ok(!tokens(text, check(text)).includes('\\bad'));
});
test('LaTeX points at UTF-16 positions and suggests a correction', () => {
  const text = '📝 第一行\n公式 $\\squrt{x}$。';
  const [d] = check(text).diagnostics;
  assert.equal(text.slice(d.from, d.to), '\\squrt');
  assert.match(d.message, /\\sqrt/);
  assert.equal(d.replacement, '\\sqrt');
  assert.ok(tokens(text, check(text)).includes('\\squrt'));
});
test('a missing group and misspelling in one alignment are both found', () => {
  const text = '\\begin{align}\nf(x) &= \\frac{x^2+1}{x-1 \\\\\ng(x) &= \\squrt{x}\n\\end{align}';
  const ds = check(text).diagnostics;
  assert.ok(ds.some(d => d.from === text.indexOf('{x-1') && d.message.includes('}')));
  assert.ok(ds.some(d => d.from === text.indexOf('\\squrt') && d.message.includes('\\sqrt')));
});
test('explicit math mode, environments, escapes and display math', () => {
  for (const text of ['\\frac{1}{\\sqrt{x}}', '\\{a\\}', '\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}']) {
    assert.deepEqual(check(text,'math').diagnostics, []);
    assert.deepEqual(check(fence('latex',text)).diagnostics, []);
    assert.deepEqual(check('$$\n'+text+'\n$$').diagnostics, []);
  }
  assert.ok(check('\\[\\frac{a}{b}').diagnostics.length);
  assert.ok(check('$x^2').diagnostics.length);
  assert.ok(check('\\unknowncommand{x}','math').diagnostics.length);
  assert.ok(check('x^2^3','math').diagnostics.length);
  assert.ok(check('```cpp\nint a;').diagnostics.length);
  assert.deepEqual(check('第一行 100% 完成，不涉及编程。').diagnostics, []);
});
for (const [lang, good, bad] of [
  ['py','def square(x):\n    return x*x','def square(:\n    return x'],
  ['cpp','int main(){return 0;}','int main( { return 0;'],
  ['js','const f = x => x*x;','const f = ;'],
  ['typescript','const a: number = 2;','const a: number = ;']
]) test(lang + ' highlights and locates invalid code', () => {
  const clean = fence(lang, good);
  const result = check(clean);
  assert.deepEqual(result.diagnostics, []);
  assert.ok(result.marks.some(m=>m[2].includes('tok-')));
  const broken = '题目\n'+fence(lang,bad);
  const issues = check(broken).diagnostics;
  assert.ok(issues.length && issues.every(d=>d.from>=broken.indexOf(bad) && d.to<=broken.lastIndexOf('\n```')));
});
test('context-aware completion supports snippets and never completes in ordinary prose', () => {
  const choose = (text, mode='markdown') => suggest(text, text.length, mode, false)?.options || [];
  assert.ok(choose('公式 $\\fr').some(o=>o.label==='\\frac' && o.template));
  assert.ok(choose('\\beg','math').some(o=>o.label==='\\begin{aligned}'));
  assert.ok(choose('```python\ndef radius(x):\n    ret').some(o=>o.label==='return'));
  assert.ok(choose('```cpp\nint dimension;\ndim').some(o=>o.label==='dimension'));
  assert.deepEqual(choose('一般的文字 ret'),[]);
  assert.deepEqual(choose('```python\n# \\fra'),[]);
  assert.deepEqual(choose('`\\fra'),[]);
});
test('bounded diagnostics and no mutation of input', () => {
  const src = '$\\bad$\n'.repeat(1000);
  const result = check(src);
  assert.ok(result.diagnostics.length > 0 && result.diagnostics.length <= 50);
  assert.equal(src.length,7000);
});

test('opening a fence suggests supported languages without leaking into its closing delimiter', () => {
  const choices=text=>suggest(text,text.length,'markdown',false)?.options || [];
  assert.ok(choices('```py').some(c=>c.label==='python'));
  assert.ok(choices('~~~').some(c=>c.label==='cpp'));
  assert.equal(choices('```py\nprint(1)\n```').length,0);
  assert.equal(choices('```text\nlet').length,0);
  assert.equal(choices('说明 `代码`').length,0);
});
test('catches unmatched math closers but ignores escapes and Markdown prices', () => {
  assert.deepEqual(check('价格为 $20 与 $30。').diagnostics,[]);
  assert.deepEqual(check('一个转义的反斜线 \\\\) 和 \\$foo').diagnostics,[]);
  assert.ok(check('x + y\\)').diagnostics.some(d=>d.from===5));
});
test('KaTeX arguments and long inputs are bounded; no quick fix rewrites legal macros', () => {
  assert.deepEqual(check('$\\frac{a}{b}+\\sqrt{c}$').diagnostics,[]);
  assert.ok(!check('$\\foo{x}$').diagnostics[0].replacement);
  assert.equal(check('x'.repeat(10001),'math').diagnostics[0].severity,'warning');
  assert.deepEqual(check('```latex\n\\begin{aligned}\nx&=y\n\\end{aligned}\n```').diagnostics,[]);
});
