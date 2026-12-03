'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const modelPath = path.join(__dirname, '../site_app/static/editor-source-model.js');
const api = require(modelPath);

function apply(model, patches, options = {}) {
  return model.transact({expectedVersion: model.snapshot().version, origin: 'source', patches, ...options});
}

function replace(model, expected, text, options = {}) {
  const start = model.snapshot().sourceMarkdown.indexOf(expected);
  assert.ok(start >= 0, 'fixture must contain the expected source');
  return apply(model, [{start, end: start + expected.length, expected, text}], options);
}

function rejected(model, transaction, error) {
  const before = model.snapshot();
  assert.equal(model.transact(transaction).error, error);
  assert.deepEqual(model.snapshot(), before, 'rejection must preserve source, selection and both histories');
}

test('selection movement preserves body version and redo while copying direction', () => {
  const model = api.create('中文 😀 尾');
  replace(model, '尾', '结');
  model.undo(1);
  const before = model.snapshot();
  const selection = {anchor: 5, focus: 1};
  const result = model.setSelection({expectedVersion: before.version, selection});
  assert.deepEqual(result, {ok: true, changed: true, version: before.version, selection});
  selection.anchor = 0;
  assert.ok(Object.isFrozen(result));
  assert.ok(Object.isFrozen(result.selection));
  assert.deepEqual(model.snapshot(), {...before, selection: {anchor: 5, focus: 1}});
  assert.equal(model.setSelection({expectedVersion: before.version,
    selection: {anchor: 5, focus: 1}}).changed, false);
  assert.equal(model.redo(before.version).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '中文 😀 结');
});

test('selection sync rejects stale versions and invalid UTF-16 boundaries atomically', () => {
  const model = api.create('中😀文');
  replace(model, '文', '字');
  const before = model.snapshot();
  assert.equal(model.setSelection({expectedVersion: 0,
    selection: {anchor: 0, focus: 0}}).error, 'version_conflict');
  for (const selection of [null, {}, {anchor: 2, focus: 3}, {anchor: -1, focus: 0},
    {anchor: 0, focus: 5}, {anchor: 0.5, focus: 0}]) {
    assert.equal(model.setSelection({expectedVersion: 1, selection}).error, 'invalid_selection');
    assert.deepEqual(model.snapshot(), before);
  }
});

test('undo restores the user selection immediately before the body transaction', () => {
  const model = api.create('甲乙丙');
  model.setSelection({expectedVersion: 0, selection: {anchor: 2, focus: 1}});
  replace(model, '乙', '中文', {selection: {anchor: 3, focus: 3}});
  model.setSelection({expectedVersion: 1, selection: {anchor: 0, focus: 0}});
  assert.equal(model.undo(1).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 2, focus: 1});
  assert.equal(model.redo(2).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 3, focus: 3});
});

test('selection sync cannot overwrite a reentrant body transaction', () => {
  const model = api.create('甲乙');
  const selection = {get anchor() { replace(model, '甲', '中'); return 0; }, focus: 1};
  assert.equal(model.setSelection({expectedVersion: 0, selection}).error, 'version_conflict');
  assert.equal(model.snapshot().sourceMarkdown, '中乙');
  assert.equal(model.snapshot().version, 1);
  assert.equal(model.snapshot().undoDepth, 1);
});

const exactSources = [
  '', '  中文 😀 e\u0301 尾部  \r\n\r\n', '\t首尾空白\t\r\n',
  String.raw`转义 \*不加粗\* 与 \\ 以及 \[字面\]`,
  String.raw`美元 $x+1$，双美元 $$x^2$$，括号 \(y\)，方括号 \[z\]`,
  '前段\r\n\r\n````tex\r\n```\r\n$x$  \\alpha\r\n````\r\n后段  ',
  '~~~python\nprint("中文 😀")\n~~~\n',
  '> 引用\n> - 项目\n>   1. 嵌套\n>\n>     缩进代码\n',
  '[align=center]跨段\r\n\r\n**粗体**\r\n[/align]',
  '| 表头 | 条件 |\r\n| --- | --- |\r\n| 中文 | \\(x>0\\) |',
  '[unknown thing="保留"]\n\n:future[x]:\n\n[/unknown]',
  ':::future\n\n看似普通的内部段落\n\n:::',
  '<widget data-x="保留">\n\n内部\n\n</widget>',
  '![图片](https://example.invalid/a.png) :floor[102:3:1]: :emoji[unknown]:',
  '# 标题\r\n\r\n    缩进代码\r\n\r\n---\r\n',
  '未闭合 $$公式\r\n\r\n后面的文字',
  '```未闭合\r\n\r\n看似普通的内部段落',
  '[color=#123456]未闭合\n\n内部段落',
  '任意原始 UTF-16：\ud800 和 \udc00\r\n'
];

for (const [index, source] of exactSources.entries()) {
  test(`zero-edit projection/source round trips preserve fixture ${index} exactly`, () => {
    const model = api.create(source);
    const before = model.snapshot();
    for (const mode of ['source', 'projection', 'source', 'projection']) {
      const projection = model.project(mode);
      assert.equal(projection.version, 0);
      let cursor = 0;
      for (const range of projection.ranges) {
        assert.equal(range.start, cursor);
        assert.equal(range.raw, source.slice(range.start, range.end));
        cursor = range.end;
      }
      assert.equal(cursor, source.length);
      assert.equal(projection.ranges.map(range => range.raw).join(''), source);
      // Even a caller submitting unchanged full-range source cannot normalize it.
      const result = apply(model, [{start: 0, end: source.length, expected: source, text: source}],
        {origin: mode === 'source' ? 'source' : 'projection'});
      assert.equal(result.ok, true);
      assert.equal(result.changed, false);
    }
    assert.deepEqual(model.snapshot(), before);
  });
}

test('browser script loads without DOM, CommonJS, a parser or dependencies', () => {
  const context = vm.createContext({});
  vm.runInContext(fs.readFileSync(modelPath, 'utf8'), context, {filename: modelPath});
  const browser = context.EditorSourceModel;
  assert.equal(typeof browser.create, 'function');
  const model = browser.create('中文 😀\r\n');
  assert.equal(model.project().ranges[0].raw, '中文 😀\r\n');
  assert.equal(replace(model, '中文', '证明').ok, true);
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '中文 😀\r\n');
});

test('projection permits plain prose and protects uncertain syntax including inner paragraphs', () => {
  const model = api.create('  中文 😀 e\u0301\r\n\r\n结束  ');
  assert.equal(model.project().ranges[0].editable, true);
  assert.equal(replace(model, '中文', '证明', {origin: 'projection'}).ok, true);
  for (const source of exactSources.slice(2, -1)) {
    const protectedModel = api.create(source);
    assert.equal(protectedModel.project().ranges[0].kind, 'protected', source);
    assert.equal(protectedModel.project('source').ranges[0].editable, true);
    rejected(protectedModel, {expectedVersion: 0, origin: 'projection', patches: [
      {start: source.length, end: source.length, expected: '', text: '续写'}
    ]}, 'protected_range');
  }
  rejected(model, {expectedVersion: 1, origin: 'projection', patches: [
    {start: 0, end: 0, expected: '', text: '**'}
  ]}, 'protected_range');
});

test('fullwidth punctuation without syntax meaning projects as editable text leaves', () => {
  const samples = ['甲：乙', '甲·乙', '甲—乙', '甲–乙', '甲…乙', '甲～乙', '甲〜乙', '甲％乙', '甲＝乙'];
  for (const source of samples) {
    const ordinary = api.create(source).project('projection').ranges[0];
    assert.equal(ordinary.kind, 'text', source);
    assert.equal(ordinary.editable, true, source);
    const ranges = exactProjection(leaves(source)).ranges;
    assert.equal(ranges.length, 1, source);
    assert.equal(ranges[0].kind, 'text', source);
    assert.equal(ranges[0].editable, true, source);
    assert.equal(ranges[0].raw, source, source);
  }
});

test('fullwidth colon paragraphs accept projection-origin transactions and undo exactly', () => {
  const source = '单行紧性追问：第2节条件能否放宽';
  const model = leaves(source), leaf = model.project().ranges[0];
  assert.equal(leaf.kind, 'text');
  assert.equal(leaf.editable, true);
  const start = source.indexOf('追问');
  assert.equal(projectApply(model, [{
    leafId: leaf.id, start: leaf.start + start, end: leaf.start + start + 2, expected: '追问', text: '补充'
  }]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '单行紧性补充：第2节条件能否放宽');
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.equal(model.redo(2).ok, true);
});

test('halfwidth colon and extension tags stay protected as whole ranges', () => {
  for (const source of ['甲:乙', ':floor[102:3:1]:', ':emoji[unknown]:']) {
    assert.equal(api.create(source).project().ranges[0].kind, 'protected', source);
    assert.equal(leaves(source).project().ranges[0].kind, 'protected', source);
  }
});

test('lone UTF-16 surrogate fixture stays protected after fullwidth colon joins the whitelist', () => {
  const source = exactSources[18];
  assert.ok(source.includes('：') && source.includes('\ud800') && source.includes('\udc00'));
  const model = api.create(source);
  assert.equal(model.project().ranges[0].kind, 'protected');
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [
    {start: source.length, end: source.length, expected: '', text: '续写'}
  ]}, 'protected_range');
  const ranges = exactProjection(leaves(source)).ranges;
  assert.equal(ranges.length, 1);
  assert.equal(ranges[0].kind, 'protected');
  assert.equal(ranges[0].raw, source);
});

test('source edits preserve every untouched byte-equivalent code unit inside protected content', () => {
  const prefix = '  \r\n[unknown]\\*保留*\r\n\r\n```tex\r\n';
  const suffix = '\r\n```\r\n$$x$$ \\(y\\)\r\n[/unknown]\r\n  ';
  const model = api.create(prefix + '待改 😀' + suffix);
  const result = replace(model, '待改', '替换为中文');
  assert.equal(result.ok, true);
  assert.equal(model.snapshot().sourceMarkdown, prefix + '替换为中文 😀' + suffix);
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, prefix + '待改 😀' + suffix);
  assert.equal(model.redo(2).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, prefix + '替换为中文 😀' + suffix);
});

test('UTF-16 selections, code points and combining characters have explicit different indices', () => {
  const source = '中😀e\u0301👩‍🔬尾';
  const boundaries = [0, 1, 3, 4, 5, 7, 8, 10, 11];
  for (const [point, offset] of boundaries.entries()) {
    assert.equal(api.codePointToUtf16(source, point), offset);
    assert.equal(api.utf16ToCodePoint(source, offset), point);
    assert.equal(api.isUtf16Boundary(source, offset), true);
  }
  for (const offset of [-1, 2, 6, 9, 12, 0.5, NaN, Infinity, '1']) {
    assert.equal(api.isUtf16Boundary(source, offset), false);
    assert.throws(() => api.utf16ToCodePoint(source, offset), RangeError);
  }
  for (const point of [-1, 9, 1.5, NaN, '1']) {
    assert.throws(() => api.codePointToUtf16(source, point), RangeError);
  }
  assert.throws(() => api.create(null), TypeError);
  assert.throws(() => api.isUtf16Boundary(null, 0), TypeError);
  const model = api.create(source);
  rejected(model, {expectedVersion: 0, origin: 'source', patches: [
    {start: 2, end: 3, expected: '\ude00', text: ''}
  ]}, 'invalid_range');
  rejected(model, {expectedVersion: 0, origin: 'source', patches: [
    {start: 0, end: 1, expected: '中', text: '文'}
  ], selection: {anchor: 2, focus: 3}}, 'invalid_selection');
  // A combining mark is a separate code point; grapheme snapping belongs to UI.
  assert.equal(apply(model, [{start: 4, end: 5, expected: '\u0301', text: '\u0308'}],
    {selection: {anchor: 5, focus: 3}}).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 5, focus: 3});
  assert.equal(model.snapshot().sourceMarkdown, '中😀e\u0308👩‍🔬尾');
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.equal(model.redo(2).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 5, focus: 3});
});

test('surrogate seams cannot make a transaction impossible to undo', () => {
  for (const [source, patch] of [
    ['\ud800x\udc00', {start: 1, end: 2, expected: 'x', text: ''}],
    ['\ud800x', {start: 1, end: 1, expected: '', text: '\udc00'}],
    ['x\udc00', {start: 1, end: 1, expected: '', text: '\ud800'}]
  ]) {
    const model = api.create(source);
    rejected(model, {expectedVersion: 0, origin: 'source', patches: [patch]}, 'invalid_range');
  }
});

test('version and original slice are independently mandatory, even when the old text still occurs', () => {
  const model = api.create('相同 相同');
  const delayed = {expectedVersion: 0, origin: 'source', patches: [
    {start: 3, end: 5, expected: '相同', text: '迟到'}
  ]};
  assert.equal(replace(model, '相同', '变化').ok, true);
  rejected(model, delayed, 'version_conflict');
  rejected(model, {...delayed, expectedVersion: 1, patches: [
    {start: 0, end: 2, expected: '相同', text: '覆盖'}
  ]}, 'source_conflict');
  for (const expectedVersion of [undefined, null, '1', -1, 1.5, NaN]) {
    rejected(model, {...delayed, expectedVersion}, 'version_conflict');
  }
});

test('atomic batches reject a late conflict without applying any earlier valid patch', () => {
  const model = api.create('甲😀乙 中间 丙丁');
  assert.equal(replace(model, '中间', '中间段', {selection: {anchor: 7, focus: 3}}).ok, true);
  assert.equal(model.undo(1).ok, true); // Preserve a nonempty redo stack on failure.
  const start = model.snapshot().sourceMarkdown.indexOf('丙');
  rejected(model, {expectedVersion: 2, origin: 'source', patches: [
    {start: 0, end: 1, expected: '甲', text: '丢失风险'},
    {start, end: start + 1, expected: '错误原文', text: ''}
  ]}, 'source_conflict');
  assert.equal(model.redo(2).ok, true);
});

test('unsorted atomic patches use old coordinates; inverse uses changed offsets', () => {
  const source = '甲😀乙\r\n中间\r\n丙丁  ';
  const model = api.create(source);
  const last = source.indexOf('丙丁');
  const middle = source.indexOf('中间');
  const result = apply(model, [
    {start: last, end: last + 2, expected: '丙丁', text: '尾😀'},
    {start: 1, end: 3, expected: '😀', text: '新增很多中文'},
    {start: middle, end: middle + 2, expected: '中间', text: ''}
  ]);
  assert.equal(result.ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '甲新增很多中文乙\r\n\r\n尾😀  ');
  assert.equal(model.snapshot().undoDepth, 1);
  const edited = model.snapshot().sourceMarkdown;
  for (const patch of result.inverse) assert.equal(edited.slice(patch.start, patch.end), patch.expected);
  // Inverse patches are usable as a transaction on the same current version.
  assert.equal(apply(model, result.inverse).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.equal(model.undo(2).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, edited);
  assert.equal(model.undo(3).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.equal(model.redo(4).ok, true);
  assert.equal(model.redo(5).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
});

test('adjacent deletions have an unambiguous inverse and preserve selection between replacements', () => {
  const model = api.create('甲乙丙丁');
  const deletion = apply(model, [
    {start: 1, end: 2, expected: '乙', text: ''},
    {start: 2, end: 3, expected: '丙', text: ''}
  ]);
  assert.equal(deletion.ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '甲丁');
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '甲乙丙丁');
  assert.equal(replace(model, '丁', '尾', {selection: {anchor: 2, focus: 2}}).ok, true);
  assert.equal(apply(model, [
    {start: 1, end: 2, expected: '乙', text: '乙乙'},
    {start: 2, end: 3, expected: '丙', text: '丙丙丙'}
  ]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '甲乙乙丙丙丙尾');
  assert.deepEqual(model.snapshot().selection, {anchor: 3, focus: 3});
});

test('overlaps and ambiguous touching insertions fail without sorting or mutating caller patches', () => {
  const model = api.create('abcd');
  for (const patches of [
    [{start: 0, end: 3, expected: 'abc', text: 'A'}, {start: 2, end: 4, expected: 'cd', text: 'B'}],
    [{start: 1, end: 1, expected: '', text: 'A'}, {start: 1, end: 1, expected: '', text: 'B'}],
    [{start: 1, end: 2, expected: 'b', text: 'A'}, {start: 2, end: 2, expected: '', text: 'B'}],
    [{start: 1, end: 1, expected: '', text: 'A'}, {start: 1, end: 2, expected: 'b', text: 'B'}]
  ]) {
    const original = structuredClone(patches);
    rejected(model, {expectedVersion: 0, origin: 'source', patches}, 'overlapping_patches');
    assert.deepEqual(patches, original);
  }
});

test('invalid descriptors and selection cannot partially change a valid batch', () => {
  const model = api.create('甲😀乙');
  const valid = {start: 0, end: 1, expected: '甲', text: '新'};
  for (const [patches, error] of [
    [null, 'invalid_patches'], [[null], 'invalid_patch'], [[{...valid, text: 1}], 'invalid_patch'],
    [[{start: 0, end: 1, text: '新'}], 'invalid_patch'],
    [[valid, {start: 99, end: 99, expected: '', text: '外'}], 'invalid_range'],
    [[{...valid, start: 1, end: 0}], 'invalid_range']
  ]) rejected(model, {expectedVersion: 0, origin: 'source', patches}, error);
  rejected(model, {expectedVersion: 0, patches: [valid]}, 'invalid_origin');
  for (const selection of [null, {}, {anchor: -1, focus: 0}, {anchor: 2, focus: 3}]) {
    rejected(model, {expectedVersion: 0, origin: 'source', patches: [valid], selection}, 'invalid_selection');
  }
  assert.throws(() => model.project('html'), RangeError);
});

test('undo/redo use monotone versions and restore exact selection and source', () => {
  const source = '甲😀乙\r\n尾  ';
  const model = api.create(source);
  assert.equal(replace(model, '乙', '中文', {selection: {anchor: 5, focus: 1}}).ok, true);
  const selected = model.snapshot();
  assert.equal(apply(model, [{start: 1, end: 1, expected: '', text: '插入'}]).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 7, focus: 3});
  assert.equal(model.undo(2).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, selected.sourceMarkdown);
  assert.deepEqual(model.snapshot().selection, selected.selection);
  const before = model.snapshot();
  assert.equal(model.redo(2).error, 'version_conflict');
  assert.equal(model.undo(2).error, 'version_conflict');
  assert.deepEqual(model.snapshot(), before);
  assert.equal(model.undo(3).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.deepEqual(model.snapshot().selection, {anchor: 0, focus: 0});
  assert.equal(model.undo(4).error, 'nothing_to_undo');
  assert.equal(model.redo(4).ok, true);
  assert.equal(model.redo(5).ok, true);
  assert.equal(model.redo(6).error, 'nothing_to_redo');
});

test('no-op preserves redo, selection and version; only a real new edit branches history', () => {
  const model = api.create('原文');
  assert.equal(replace(model, '原', '新').ok, true);
  assert.equal(model.undo(1).ok, true);
  const before = model.snapshot();
  for (const patches of [[], [{start: 0, end: 2, expected: '原文', text: '原文'}],
    [{start: 1, end: 1, expected: '', text: ''}],
    [{start: 0, end: 1, expected: '原', text: '原文'},
      {start: 1, end: 2, expected: '文', text: ''}]]) {
    const result = apply(model, patches, {selection: {anchor: 2, focus: 2}});
    assert.equal(result.changed, false);
    assert.deepEqual(model.snapshot(), before);
  }
  assert.equal(model.redo(2).ok, true);
  assert.equal(model.undo(3).ok, true);
  assert.equal(replace(model, '原', '另').ok, true);
  assert.equal(model.snapshot().redoDepth, 0);
  assert.equal(model.redo(5).error, 'nothing_to_redo');
});

test('delayed async patch cannot overwrite a newer edit or an undo ABA cycle', async () => {
  const model = api.create('中文 😀 保留');
  const request = {expectedVersion: 0, origin: 'source', patches: [
    {start: 0, end: 2, expected: '中文', text: '异步结果'}
  ]};
  const pending = Promise.resolve().then(() => model.transact(request));
  assert.equal(replace(model, '保留', '用户修改').ok, true);
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '中文 😀 保留');
  const before = model.snapshot();
  assert.equal((await pending).error, 'version_conflict');
  assert.deepEqual(model.snapshot(), before);
  assert.equal(model.redo(2).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '中文 😀 用户修改');
});

test('caller mutation of inputs, projections, snapshots and receipts cannot corrupt undo history', () => {
  const model = api.create('原文😀');
  const patch = {start: 0, end: 1, expected: '原', text: '新'};
  const selection = {anchor: 4, focus: 1};
  const result = apply(model, [patch], {selection});
  patch.text = '恶意变化';
  selection.anchor = 0;
  assert.throws(() => { model.snapshot().sourceMarkdown = ''; }, TypeError);
  assert.throws(() => { model.snapshot().selection.anchor = 0; }, TypeError);
  assert.throws(() => { model.project().ranges[0].raw = ''; }, TypeError);
  assert.throws(() => { result.inverse[0].text = '丢文'; }, TypeError);
  assert.throws(() => { result.patches.push(patch); }, TypeError);
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '原文😀');
  assert.equal(model.redo(2).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 4, focus: 1});
  assert.equal(model.snapshot().sourceMarkdown, '新文😀');
});

test('deterministic edit sequences undo and redo to recorded exact sources without serialization', () => {
  let seed = 5171;
  function random(size) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed % size;
  }
  const model = api.create('  中文😀e\u0301\r\n[unknown]$$x$$[/unknown]\r\n');
  const sources = [model.snapshot().sourceMarkdown];
  const fragments = ['', '中', '😀', '\r\n', '\\*', '$$y$$', 'e\u0301', '  '];
  for (let i = 0; i < 100; i++) {
    const source = model.snapshot().sourceMarkdown;
    const boundaries = [0];
    let offset = 0;
    for (const point of source) { offset += point.length; boundaries.push(offset); }
    const a = random(boundaries.length), b = random(boundaries.length);
    const start = boundaries[Math.min(a, b)], end = boundaries[Math.max(a, b)];
    const text = fragments[random(fragments.length)];
    const expectedSource = source.slice(0, start) + text + source.slice(end);
    const result = apply(model, [{start, end, expected: source.slice(start, end), text}]);
    assert.equal(result.ok, true);
    assert.equal(model.snapshot().sourceMarkdown, expectedSource);
    if (expectedSource !== source) sources.push(expectedSource);
  }
  assert.ok(sources.length > 30);
  for (let i = sources.length - 2; i >= 0; i--) {
    assert.equal(model.undo(model.snapshot().version).ok, true);
    assert.equal(model.snapshot().sourceMarkdown, sources[i]);
  }
  for (let i = 1; i < sources.length; i++) {
    assert.equal(model.redo(model.snapshot().version).ok, true);
    assert.equal(model.snapshot().sourceMarkdown, sources[i]);
  }
});

function leaves(source) {
  return api.create(source, {capability: 'source-leaves-v1'});
}

function leafPatch(model, raw, text, relativeStart = 0, relativeEnd = raw.length) {
  const leaf = model.project().ranges.find(range => range.editable && range.raw === raw);
  assert.ok(leaf, `editable leaf missing: ${raw}`);
  return {leafId: leaf.id, start: leaf.start + relativeStart, end: leaf.start + relativeEnd,
    expected: raw.slice(relativeStart, relativeEnd), text};
}

function projectApply(model, patches, extra = {}) {
  return apply(model, patches, {origin: 'projection', ...extra});
}

function exactProjection(model) {
  const source = model.snapshot().sourceMarkdown, projection = model.project();
  let cursor = 0;
  assert.ok(Object.isFrozen(projection));
  assert.ok(Object.isFrozen(projection.ranges));
  for (const range of projection.ranges) {
    assert.equal(range.start, cursor);
    assert.ok(range.end > range.start);
    assert.ok(api.isUtf16Boundary(source, range.start));
    assert.ok(api.isUtf16Boundary(source, range.end));
    assert.equal(range.raw, source.slice(range.start, range.end));
    assert.equal(range.editable, range.kind === 'text');
    assert.ok(Object.isFrozen(range));
    assert.ok(Object.isFrozen(range.marks));
    assert.equal(typeof range.id, 'string');
    assert.equal(typeof range.blockId, 'string');
    cursor = range.end;
  }
  assert.equal(cursor, source.length);
  assert.equal(projection.ranges.map(range => range.raw).join(''), source);
  assert.equal(new Set(projection.ranges.map(range => range.id)).size, projection.ranges.length);
  return projection;
}

for (const [index, source] of exactSources.entries()) {
  test(`source-leaves-v1 preserves continuous frozen UTF-16 slices for fixture ${index}`, () => {
    const model = leaves(source), before = model.snapshot();
    exactProjection(model);
    assert.equal(model.project('source').ranges[0].raw, source);
    assert.deepEqual(model.snapshot(), before);
  });
}

test('capability is fixed per instance and default callers retain their projection shape', () => {
  const source = '# 标题\r\n正文 **粗体**', options = {capability: 'source-leaves-v1'};
  const model = api.create(source, options);
  options.capability = undefined;
  assert.equal(model.project().capability, 'source-leaves-v1');
  assert.ok(model.project().ranges.some(range => range.editable));
  const ordinary = api.create(source);
  assert.deepEqual(ordinary.project(), {version: 0, mode: 'projection', ranges: [
    {start: 0, end: source.length, raw: source, kind: 'protected', editable: false}
  ]});
  assert.equal(replace(ordinary, '标题', '新标题', {origin: 'projection',
    capability: 'source-leaves-v1'}).error, 'protected_range');
  for (const capability of [null, false, '', 'future-v2']) {
    assert.throws(() => api.create('正文', {capability}), RangeError);
  }
  assert.throws(() => api.create('正文', null), TypeError);
});

test('ATX levels, prefixes, closing suffixes and empty headings retain original source', () => {
  for (let level = 1; level <= 6; level++) {
    const source = '   ' + '#'.repeat(level) + '\t 标题 😀  ### \t\r\n正文\r\n';
    const model = leaves(source), ranges = exactProjection(model).ranges;
    const heading = ranges.find(range => range.raw === '标题 😀');
    assert.equal(heading.blockKind, 'heading');
    assert.equal(heading.level, level);
    assert.deepEqual(heading.marks, []);
    assert.equal(projectApply(model, [leafPatch(model, '标题 😀', '新标题 e\u0301')]).ok, true);
    assert.equal(model.snapshot().sourceMarkdown, source.replace('标题 😀', '新标题 e\u0301'));
    exactProjection(model);
    assert.equal(model.undo(1).ok, true);
    assert.equal(model.snapshot().sourceMarkdown, source);
  }
  for (const source of ['#', '# ', '  ##\t', '# ###', '###  ###  \r\n']) {
    const model = leaves(source);
    assert.equal(exactProjection(model).ranges.some(range => range.editable), false);
    rejected(model, {expectedVersion: 0, origin: 'projection', patches: [
      {leafId: 'missing', start: source.length, end: source.length, expected: '', text: '插入'}
    ]}, 'invalid_leaf');
  }
});

test('single-level inline marks expose exact text leaves with immutable metadata', () => {
  const source = '前文 **粗体**，__另一粗体__、*斜体*，_另一斜体_、~~删除~~、[u]下划线[/u]。';
  const model = leaves(source), projection = exactProjection(model);
  for (const [raw, mark] of [['粗体', 'strong'], ['另一粗体', 'strong'], ['斜体', 'em'],
    ['另一斜体', 'em'], ['删除', 'del'], ['下划线', 'u']]) {
    const leaf = projection.ranges.find(range => range.raw === raw);
    assert.ok(leaf.editable);
    assert.deepEqual(leaf.marks, [mark]);
    assert.throws(() => leaf.marks.push('strong'), TypeError);
    assert.throws(() => { leaf.raw = '变化'; }, TypeError);
  }
  assert.equal(projectApply(model, [leafPatch(model, '粗体', '加粗中文😀')]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source.replace('粗体', '加粗中文😀'));
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.equal(model.redo(2).ok, true);
});

test('math atoms preserve TeX, multiline display and legacy boundaries as readonly source', () => {
  const source = '前文 $x+1$、$100$、$x+\\$y$、\\(y^2\\) 后文\r\n\r\n' +
    '$$\r\n## 公式内部\r\n\r\nx^2\r\n$$\r\n\r\n末段';
  const model = leaves(source), ranges = exactProjection(model).ranges;
  assert.deepEqual(ranges.filter(range => range.kind === 'math').map(range => range.raw),
    ['$x+1$', '$100$', '$x+\\$y$', '\\(y^2\\)', '$$\r\n## 公式内部\r\n\r\nx^2\r\n$$']);
  assert.ok(!ranges.some(range => range.level !== null));
  assert.equal(projectApply(model, [leafPatch(model, '前文', '起首'), leafPatch(model, '末段', '收尾😀')]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source.replace('前文', '起首').replace('末段', '收尾😀'));
  const atom = model.project().ranges.find(range => range.kind === 'math');
  rejected(model, {expectedVersion: 1, origin: 'projection', patches: [
    {leafId: atom.id, start: atom.start + 1, end: atom.end - 1, expected: 'x+1', text: 'z'}
  ]}, 'protected_range');
  const legacy = leaves('甲 \\(a\r\n\r\n## 内部\r\nb\\) 乙');
  assert.equal(exactProjection(legacy).ranges.filter(range => range.kind === 'math').length, 1);
  assert.ok(!legacy.project().ranges.some(range => range.blockKind === 'heading'));
});

test('closed fences protect all inner syntax and safely separate adjacent paragraphs', () => {
  const source = '前文\r\n\r\n````tex\r\n```\r\n## 内部 $x$\r\n\r\n内部段落\r\n```` \r\n后文';
  const model = leaves(source), ranges = exactProjection(model).ranges;
  assert.equal(ranges.find(range => range.kind === 'protected').raw,
    '````tex\r\n```\r\n## 内部 $x$\r\n\r\n内部段落\r\n```` \r\n');
  assert.deepEqual(ranges.filter(range => range.editable).map(range => range.raw), ['前文', '后文']);
  assert.equal(projectApply(model, [leafPatch(model, '前文', '起首'), leafPatch(model, '后文', '结尾')]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source.replace('前文', '起首').replace('后文', '结尾'));
  assert.equal(leaves('~~~js\n$x$\n~~~\n正文').project().ranges.find(range => range.editable).raw, '正文');
});

test('uncertain scopes never reopen an apparent inner paragraph at a blank line', () => {
  const uncertain = ['[unknown]\n\n内部\n\n[/unknown]', '[color=red]内部\n\n后段',
    ':::future\n\n内部\n\n:::', '<widget>\n\n内部\n\n</widget>',
    '> 引用\n\n后段', '- 列表\n\n后段', '    代码\n\n后段',
    '```未闭合\n\n内部', '~~~未闭合\n\n内部', '**未闭合\n\n内部',
    '**外 *内* 外**', '*外 **内** 外*', '[u]外 [u]内[/u] 外[/u]', '**甲 _乙** 丙_',
    '***混合***', 'a_b_c', '前**粗体**后', '**空白 **', '\\*转义\\*', '&amp;实体',
    '[链接](https://example.invalid)', 'https://example.invalid/$x$', '`$x$`',
    '\\[方括号\\]', '$未闭合\n\n后段', '$ cross$', '$cross $', '$x$2', '$$未闭合',
    '$cross\nline$', '$before `code` after$', '\\(未闭合\n\n后段',
    '##无空格', '####### 太多', '标题\n---', '\t缩进'];
  for (const raw of uncertain) {
    const source = '安全前段\n\n' + raw + '\n\n看似普通的内部段落';
    const model = leaves(source), ranges = exactProjection(model).ranges;
    assert.deepEqual(ranges.filter(range => range.editable).map(range => range.raw), ['安全前段'], raw);
    assert.equal(ranges.at(-1).kind, 'protected', raw);
    assert.ok(ranges.at(-1).raw.includes('看似普通的内部段落'), raw);
    assert.equal(projectApply(model, [leafPatch(model, '安全前段', '可改前段')]).ok, true, raw);
  }
});

test('leaf identities are scoped to instance and version, including after undo ABA', () => {
  const source = '# 标题\n\n正文', model = leaves(source), other = leaves(source);
  const patch = leafPatch(model, '标题', '新标题');
  assert.deepEqual(model.project(), model.project());
  rejected(other, {expectedVersion: 0, origin: 'projection', patches: [patch]}, 'invalid_leaf');
  for (const leafId of [undefined, 'fake']) {
    rejected(model, {expectedVersion: 0, origin: 'projection', patches: [{...patch, leafId}]}, 'invalid_leaf');
  }
  assert.equal(projectApply(model, [patch]).ok, true);
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  rejected(model, {expectedVersion: 2, origin: 'projection', patches: [patch]}, 'invalid_leaf');
  assert.equal(model.redo(2).ok, true);
});

test('submitted patches stay inside named editable leaves before adjacent replacements coalesce', () => {
  const model = leaves('前 **粗体** 后\r\n\r\n结束'), ranges = model.project().ranges;
  const leaf = ranges.find(range => range.raw === '粗体');
  for (const range of ranges.filter(range => !range.editable)) {
    rejected(model, {expectedVersion: 0, origin: 'projection', patches: [
      {leafId: range.id, start: range.start, end: range.end, expected: range.raw, text: ''}
    ]}, 'protected_range');
  }
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [
    {leafId: leaf.id, start: leaf.start - 2, end: leaf.end, expected: '**粗体', text: '越界'}
  ]}, 'protected_range');
  const first = leafPatch(model, '粗体', '中文', 0, 1);
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [first,
    {...leafPatch(model, '粗体', '字', 1, 2), leafId: ranges.find(range => range.raw === '前').id}
  ]}, 'protected_range');
  assert.equal(projectApply(model, [first, leafPatch(model, '粗体', '字', 1, 2)]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '前 **中文字** 后\r\n\r\n结束');
  assert.equal(model.undo(1).ok, true);
});

test('full rescan rejects syntax, vanished leaves and changed flanking without touching redo', () => {
  for (const [source, raw, text] of [
    ['普通段落', '普通段落', '# 标题'], ['普通段落', '普通段落', '- 列表'],
    ['普通段落', '普通段落', '**粗体**'], ['普通段落', '普通段落', '新\n段'],
    ['普通段落', '普通段落', '\\*'], ['普通段落', '普通段落', '&amp;'],
    ['普通段落', '普通段落', ''], ['普通段落', '普通段落', ' 首尾 '],
    ['**粗体**', '粗体', ''], ['**粗体**', '粗体', ' 内空白 '],
    ['**粗体**', '粗体', '中_文'], ['标题\n\n正文', '标题', '## 标题'],
    ['$x$后文', '后文', '2后文'], ['**粗体**。', '。', '字'],
    ['前。**粗体**', '前。', '前']
  ]) {
    const model = leaves(source);
    replace(model, raw, raw + '改');
    model.undo(1);
    rejected(model, {expectedVersion: 2, origin: 'projection', patches: [leafPatch(model, raw, text)]}, 'protected_range');
    assert.equal(model.redo(2).ok, true);
  }
});

test('leaf boundary insertions shift readonly neighbors without claiming their boundaries', () => {
  const source = '# 标题\r\n\r\n前 **粗体** 后 $x$ 尾\r\n', model = leaves(source);
  const patches = [leafPatch(model, '标题', '首', 0, 0),
    leafPatch(model, '粗体', '末', 2, 2), leafPatch(model, '尾', '加', 0, 0)];
  assert.equal(projectApply(model, patches.reverse()).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, '# 首标题\r\n\r\n前 **粗体末** 后 $x$ 加尾\r\n');
  exactProjection(model);
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.equal(model.redo(2).ok, true);
});

test('source and projection share exact CRLF history and selections while cursor movement keeps redo', () => {
  const source = '# 标题😀\r\n\r\n**粗体** 与 $x$\r\n', model = leaves(source);
  model.setSelection({expectedVersion: 0, selection: {anchor: 6, focus: 2}});
  assert.equal(projectApply(model, [leafPatch(model, '标题😀', '新标题')],
    {selection: {anchor: 5, focus: 2}}).ok, true);
  const intermediate = model.snapshot().sourceMarkdown;
  assert.equal(replace(model, '$x$', '$$ y $$').ok, true);
  const final = model.snapshot().sourceMarkdown;
  assert.equal(model.undo(2).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, intermediate);
  assert.equal(model.undo(3).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
  assert.deepEqual(model.snapshot().selection, {anchor: 6, focus: 2});
  model.setSelection({expectedVersion: 4, selection: {anchor: 0, focus: 0}});
  const before = model.snapshot();
  assert.equal(projectApply(model, [leafPatch(model, '粗体', '粗体')],
    {selection: {anchor: 1, focus: 1}}).changed, false);
  assert.deepEqual(model.snapshot(), before);
  assert.equal(model.redo(4).ok, true);
  assert.deepEqual(model.snapshot().selection, {anchor: 5, focus: 2});
  assert.equal(model.redo(5).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, final);
});

test('projection copies each caller descriptor once and rejects reentrant body changes', () => {
  const model = leaves('**原文**'), rawPatch = leafPatch(model, '原文', '新文');
  const counts = {}, patch = {};
  for (const key of ['start', 'end', 'expected', 'text', 'leafId']) {
    Object.defineProperty(patch, key, {get() {
      counts[key] = (counts[key] || 0) + 1;
      return counts[key] === 1 ? rawPatch[key] : '错误';
    }});
  }
  assert.equal(projectApply(model, [patch]).ok, true);
  assert.deepEqual(counts, {start: 1, end: 1, expected: 1, text: 1, leafId: 1});
  const reentrant = leaves('**原文**'), reentrantPatch = leafPatch(reentrant, '原文', '迟到');
  Object.defineProperty(reentrantPatch, 'text', {get() {
    replace(reentrant, '原文', '并发');
    return '迟到';
  }});
  assert.equal(projectApply(reentrant, [reentrantPatch]).error, 'version_conflict');
  assert.equal(reentrant.snapshot().sourceMarkdown, '**并发**');
  assert.equal(reentrant.snapshot().undoDepth, 1);
});

test('projection UTF-16 boundaries and late conflicts reject the whole batch atomically', () => {
  const model = leaves('前😀 **粗体** 后'), valid = leafPatch(model, '粗体', '新文');
  const emoji = model.project().ranges.find(range => range.raw === '前😀');
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [valid,
    {leafId: emoji.id, start: emoji.start + 2, end: emoji.end, expected: '\ude00', text: ''}
  ]}, 'invalid_range');
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [valid,
    {...leafPatch(model, '后', '尾'), expected: '冲突'}
  ]}, 'source_conflict');
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [valid],
    selection: {anchor: 2, focus: 3}}, 'invalid_selection');
  assert.equal(projectApply(model, [leafPatch(model, '前😀', '前e\u0301😀')]).ok, true);
  exactProjection(model);
});

test('paragraph soft breaks and ATX interruption retain distinct blocks and exact CRLF', () => {
  const source = '  前段  \r\n续行\r\n## **结论** $x$ ###\r\n尾段\r\n\r\n末段';
  const model = leaves(source), ranges = exactProjection(model).ranges;
  const front = ranges.find(range => range.raw === '前段');
  const continuation = ranges.find(range => range.raw === '续行');
  const heading = ranges.find(range => range.raw === '结论');
  assert.equal(front.blockId, continuation.blockId);
  assert.notEqual(heading.blockId, front.blockId);
  assert.equal(heading.blockKind, 'heading');
  assert.equal(heading.level, 2);
  assert.deepEqual(heading.marks, ['strong']);
  assert.equal(projectApply(model, [leafPatch(model, '前段', '首段'),
    leafPatch(model, '续行', '续写'), leafPatch(model, '结论', '定理')]).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source.replace('前段', '首段').replace('续行', '续写').replace('结论', '定理'));
  assert.equal(model.undo(1).ok, true);
  assert.equal(model.snapshot().sourceMarkdown, source);
});

test('conservative dollar guards protect Unicode numbers, nonstandard whitespace and internal markers', () => {
  for (const source of ['$x$２', '$x$١', '$x$𝟚', '$x$²', '$\u0085x$', '$x\u0085$',
    '$\u001cx$', '$x\u001c$', '$[community-placeholder-0]$']) {
    const ranges = exactProjection(leaves(source)).ranges;
    assert.equal(ranges.length, 1, source);
    assert.equal(ranges[0].kind, 'protected', source);
  }
});

test('opt-in no-ops still require a real leaf, while source no-ops and empty batches remain available', () => {
  const source = '**正文**', model = leaves(source), before = model.snapshot();
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [
    {start: 0, end: source.length, expected: source, text: source}
  ]}, 'invalid_leaf');
  const delimiter = model.project().ranges.find(range => range.kind === 'delimiter');
  rejected(model, {expectedVersion: 0, origin: 'projection', patches: [
    {leafId: delimiter.id, start: delimiter.start, end: delimiter.end, expected: delimiter.raw, text: delimiter.raw}
  ]}, 'protected_range');
  assert.equal(projectApply(model, []).changed, false);
  assert.equal(projectApply(model, [leafPatch(model, '正文', '正文')]).changed, false);
  assert.equal(replace(model, source, source).changed, false);
  assert.deepEqual(model.snapshot(), before);
  const id = model.project().ranges.find(range => range.editable).id;
  model.setSelection({expectedVersion: 0, selection: {anchor: 2, focus: 4}});
  assert.equal(model.project().ranges.find(range => range.editable).id, id);
  const empty = leaves('');
  assert.deepEqual(empty.project().ranges, []);
  assert.equal(projectApply(empty, []).ok, true);
  assert.equal(replace(model, '**正文**', '原始正文').ok, true);
  assert.equal(model.project().capability, 'source-leaves-v1');
});

test('mixed source fragments always produce complete immutable raw slices without parser dependencies', () => {
  const context = vm.createContext({});
  vm.runInContext(fs.readFileSync(modelPath, 'utf8'), context, {filename: modelPath});
  const browser = context.EditorSourceModel.create('# 标题\r\n**粗体** $x$', {capability: 'source-leaves-v1'});
  assert.ok(browser.project().ranges.some(range => range.editable && range.marks[0] === 'strong'));
  let seed = 731;
  const fragments = ['文', '😀', 'e\u0301', '\r\n', '\n\n', '# ', '**', '_', '~~', '[u]', '[/u]',
    '$', '$$', '\\(', '\\)', '```', '~~~', '[unknown]', '  ', '\r', '\ud800', '\udc00', '> ', '&amp;'];
  for (let i = 0; i < 180; i++) {
    let source = '';
    for (let j = 0; j < 12; j++) {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      source += fragments[seed % fragments.length];
    }
    exactProjection(leaves(source));
  }
});
