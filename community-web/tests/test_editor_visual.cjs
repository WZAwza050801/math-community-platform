'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {create} = require('../site_app/static/editor-visual.js');
const staticRoot = path.join(__dirname, '../site_app/static');
const point = n => ({anchor: n, focus: n});
const plain = value => JSON.parse(JSON.stringify(value));

test('source commands, backward selection, undo and redo use model receipts', () => {
  const editor = create('abcd');
  assert.equal(editor.apply('a**bc**d', {before: {anchor: 3, focus: 1}, after: {anchor: 5, focus: 3}}).ok, true);
  assert.equal(editor.snapshot().undoDepth, 1);
  assert.deepEqual(editor.undo().selection, {anchor: 3, focus: 1});
  assert.equal(editor.snapshot().sourceMarkdown, 'abcd');
  assert.deepEqual(editor.redo().selection, {anchor: 5, focus: 3});
  assert.equal(editor.snapshot().sourceMarkdown, 'a**bc**d');
});

test('stale command cannot alter text, selection or history', () => {
  const editor = create('abc');
  editor.apply('abcd', {after: point(4)});
  const previous = editor.snapshot();
  assert.equal(editor.apply('oops', {version: 0, before: point(1)}).error, 'version_conflict');
  assert.deepEqual(editor.snapshot(), previous);
});

test('no-op keeps redo; draft reset clears both history directions', () => {
  const editor = create('a');
  editor.apply('ab'); editor.undo();
  assert.equal(editor.apply('a', {before: point(1)}).changed, false);
  assert.equal(editor.snapshot().redoDepth, 1);
  editor.reset('草稿');
  assert.equal(editor.snapshot().sourceMarkdown, '草稿');
  assert.equal(editor.snapshot().undoDepth, 0);
  assert.equal(editor.snapshot().redoDepth, 0);
  assert.equal(editor.undo().ok, false);
});

for (const [before, after] of [['甲😀乙', '甲😁乙'], ['😀乙', '乙'], ['甲乙', '甲😀乙'], ['😀😀', '😀']]) {
  test('minimal diff preserves UTF16 boundaries: ' + before + ' → ' + after, () => {
    const editor = create(before);
    assert.equal(editor.apply(after).ok, true);
    assert.equal(editor.snapshot().sourceMarkdown, after);
    assert.equal(editor.undo().ok, true);
    assert.equal(editor.snapshot().sourceMarkdown, before);
    assert.equal(editor.redo().ok, true);
    assert.equal(editor.snapshot().sourceMarkdown, after);
  });
}

test('projection refuses unsupported syntax and protected documents', () => {
  const editor = create('普通文本');
  assert.equal(editor.apply('普通**文本**', {origin: 'projection'}).error, 'protected_range');
  assert.equal(editor.snapshot().sourceMarkdown, '普通文本');
  const complex = create('未知\r\n[u]内容[/u]\n$$x$$');
  assert.equal(complex.project().ranges[0].editable, false);
  assert.equal(complex.apply('替换', {origin: 'projection'}).ok, false);
  assert.equal(complex.snapshot().undoDepth, 0);
});

// Deterministic DOM/event adapter: these are contract checks, not browser/IME acceptance.
function fixture(source = '正文', withPreview = false, leaves = false, withDraft = false) {
  class FakeEvent {
    constructor(type, options = {}) { this.type = type; Object.assign(this, options); this.defaultPrevented = false; }
    preventDefault() { this.defaultPrevented = true; }
    stopPropagation() { this.stopped = true; }
  }
  let document;
  class Element {
    constructor() { this.nodeType = 1; this.listeners = new Map(); this._attributes = {}; this.dataset = {}; this.hidden = false; this.childNodes = []; this._childElementCount = null; this.writes = 0; }
    get parentNode() { return this.parent; }
    get hidden() { return this.hasAttributes() && this.getAttribute('hidden') !== null; }
    set hidden(value) { if (value) this.setAttribute('hidden', ''); else this.removeAttribute('hidden'); }
    get contentEditable() { return this.getAttribute('contenteditable') || 'inherit'; }
    set contentEditable(value) { this.setAttribute('contenteditable', value); }
    get className() { return this.getAttribute('class') || ''; }
    set className(value) { this.setAttribute('class', value); }
    get attributes() { return Object.entries(this._attributes).map(([name, value]) => ({name, value})); }
    get childElementCount() { return this._childElementCount ?? this.children.length; }
    set childElementCount(value) { this._childElementCount = value; }
    addEventListener(type, fn) { const list = this.listeners.get(type) || []; list.push(fn); this.listeners.set(type, list); }
    dispatchEvent(event) {
      if (!event.target) event.target = this;
      for (const fn of this.listeners.get(event.type) || []) fn(event);
      if (event.bubbles && !event.stopped && this.parent) this.parent.dispatchEvent(event);
      return !event.defaultPrevented;
    }
    emit(type, options = {}) { const event = new FakeEvent(type, options); this.dispatchEvent(event); return event; }
    setAttribute(name, value) { this._attributes[name] = String(value); }
    getAttribute(name) { return this._attributes[name] ?? null; }
    hasAttribute(name) { return Object.hasOwn(this._attributes, name); }
    removeAttribute(name) { delete this._attributes[name]; }
    hasAttributes() { return Object.keys(this._attributes).length > 0; }
    get textContent() { return this.childNodes.map(node => node.textContent).join(''); }
    set textContent(value) {
      this.writes++; this._childElementCount = null;
      for (const node of this.childNodes) node.parent = null;
      this.childNodes = [];
      if (value) this.append(document.createTextNode(value));
    }
    get firstChild() { return this.childNodes[0] || null; }
    get children() { return this.childNodes.filter(node => node instanceof Element); }
    append(...nodes) { for (const node of nodes) { node.parent = this; this.childNodes.push(node); } }
    contains(node) { return node === this || this.childNodes.some(child => child === node || child.contains?.(node)); }
    focus() { const old = document.activeElement; document.activeElement = this; if (old && old !== this) old.emit('blur'); }
    setSelectionRange(start, end, direction = 'forward') { this.selectionStart = start; this.selectionEnd = end; this.selectionDirection = direction; }
    querySelector(key) { return this.fields?.[key] || null; }
    querySelectorAll(key) { return this.lists?.[key] || []; }
    closest(key) { return key === 'form' ? form : key === 'label' ? label : key === '[data-editor-source]' ? region : null; }
    matches(key) { return key === '[data-editor-history]' && Boolean(this.dataset.editorHistory); }
    click() { this.emit('click'); }
    replaceChildren(...nodes) { this.textContent = ''; this.append(...nodes); }
  }
  const selection = {anchorNode: null, focusNode: null, anchorOffset: 0, focusOffset: 0,
    setBaseAndExtent(anchorNode, anchorOffset, focusNode, focusOffset) { Object.assign(this, {anchorNode, anchorOffset, focusNode, focusOffset}); }};
  document = new Element(); document.body = new Element(); document.activeElement = document.body;
  document.getSelection = () => selection;
  document.createElement = tag => Object.assign(new Element(), {tagName: tag.toUpperCase()});
  document.createTextNode = textContent => ({nodeType: 3, textContent, get parentNode() { return this.parent; }});
  document.createRange = () => ({selectNodeContents() {}, setEnd(node, offset) { this.offset = offset; }, toString() { return 'x'.repeat(this.offset); }});
  const form = new Element(), input = new Element(), label = new Element(), region = new Element(), surface = new Element(), status = new Element(), toolbar = new Element();
  input.value = source; input.setSelectionRange(0, 0); input.parent = form;
  surface.parent = form;
  const buttons = ['source', 'visual'].map(mode => { const button = new Element(); button.dataset.editorSurface = mode; return button; });
  if (leaves) buttons[1].dataset.editorCapability = 'source-leaves-v1';
  const toggle = new Element(), preview = new Element(), output = new Element(), previewStatus = new Element(), workspace = new Element();
  preview.fields = {'[data-preview-output]': output, '[data-preview-status]': previewStatus};
  form.fields = {'textarea[name="sourceMarkdown"]': input, '[data-editor-visual]': surface,
    '[data-editor-source]': region, '[data-editor-visual-status]': status,
    '[data-preview-toggle]': withPreview ? toggle : null, '[data-editor-workspace]': withPreview ? workspace : null};
  form.lists = {'[data-editor-surface]': buttons}; form.elements = {};
  if (withDraft) {
    form.elements.sourceMarkdown = input;
    form.setAttribute('action', '/discussions/102/reply');
    for (const name of ['status', 'restore', 'forget', 'choice', 'choice-label', 'discard',
      'others', 'other-count', 'other-choice', 'other-restore', 'other-delete']) {
      form.fields['[data-draft-' + name + ']'] = new Element();
    }
  }
  document.querySelectorAll = key => key === '[data-editor-math]' ? [toolbar] :
    key === '[data-content-preview]' && withPreview ? [preview] : key === '[data-editor-draft]' && withDraft ? [form] : [];
  const memoryStorage = () => {
    const values = new Map();
    return {get length() { return values.size; }, key: index => [...values.keys()][index] ?? null,
      getItem: key => values.get(key) ?? null, setItem(key, value) { values.set(key, String(value)); },
      removeItem(key) { values.delete(key); }};
  };
  const localStorage = memoryStorage(), sessionStorage = memoryStorage();
  const window = new Element(); window.innerWidth = 390; window.matchMedia = () => new Element();
  const pending = [], timers = new Map(); let timerId = 0;
  const context = vm.createContext({document, window, Event: FakeEvent, InputEvent: FakeEvent, AbortController, localStorage, sessionStorage,
    setTimeout(fn) { const id = ++timerId; timers.set(id, fn); return id; }, clearTimeout(id) { timers.delete(id); },
    requestAnimationFrame() {}, fetch(url, options) { return new Promise(resolve => pending.push({url, options, resolve})); }});
  const load = name => vm.runInContext(fs.readFileSync(path.join(staticRoot, name), 'utf8'), context);
  if (withPreview) load('content-preview.js'); // production order: preview is deferred in head
  load('editor-source-model.js'); load('editor-visual.js'); window.EditorVisual = context.EditorVisual;
  if (withDraft) load('editor-draft.js');
  const editor = window.EditorVisual.get(form);
  const selectVisual = (anchor, focus = anchor) => selection.setBaseAndExtent(surface.firstChild || surface, anchor, surface.firstChild || surface, focus);
  let changes = 0;
  input.addEventListener('input', () => changes++);
  const nativeSource = text => { input.emit('beforeinput', {inputType: 'insertText'}); input.value = text; input.setSelectionRange(text.length, text.length); input.emit('input', {bubbles: true}); };
  const nativeVisual = text => { surface.emit('beforeinput', {inputType: 'insertText'}); surface.textContent = text; selectVisual(text.length); surface.emit('input', {bubbles: true}); };
  const leafNodes = () => surface.children.flatMap(block => block.children);
  const selectLeaf = (raw, anchor = 0, focus = anchor) => {
    const node = leafNodes().find(item => item.textContent === raw);
    assert.ok(node, 'projected leaf ' + raw);
    selection.setBaseAndExtent(node.firstChild || node, anchor, node.firstChild || node, focus);
    return node;
  };
  return {editor, form, input, surface, status, label, region, buttons, document, selectVisual, nativeSource, nativeVisual, leafNodes, selectLeaf,
    changes: () => changes, toggle, preview, output, workspace, context, load, pending, Element, toolbar, localStorage,
    elapse() { const current = [...timers.values()]; timers.clear(); current.forEach(fn => fn()); }};
}

test('surface switches preserve complex raw source and emit no body input', () => {
  const raw = '# 未知\r\n[u]保留[/u]\n\\(x\\)\n:floor[1:2:3]:';
  const f = fixture(raw);
  assert.equal(f.editor.setSurface('visual'), true);
  assert.equal(f.surface.textContent, raw);
  assert.equal(f.surface.contentEditable, 'false');
  assert.match(f.status.textContent, /保护状态/);
  f.editor.setSurface('source');
  assert.equal(f.input.value, raw); assert.equal(f.changes(), 0);
  assert.equal(f.editor.snapshot().undoDepth, 0);
});

test('visual input bridges one textarea input; unified history crosses surfaces', () => {
  const f = fixture('甲');
  f.editor.setSurface('visual'); f.selectVisual(1); f.nativeVisual('甲乙');
  assert.equal(f.input.value, '甲乙'); assert.equal(f.changes(), 1);
  assert.equal(f.editor.snapshot().undoDepth, 1);
  f.editor.setSurface('source');
  assert.equal(f.editor.replaceRange('丙', 2, 2), true);
  f.editor.setSurface('visual');
  f.editor.undo(); assert.equal(f.input.value, '甲乙');
  f.editor.undo(); assert.equal(f.input.value, '甲');
  f.editor.redo(); assert.equal(f.input.value, '甲乙');
});

test('visual unsupported input rolls back and commands cannot bypass projection', () => {
  const f = fixture('正文'); f.editor.setSurface('visual'); f.selectVisual(2);
  f.nativeVisual('正文**');
  assert.equal(f.input.value, '正文'); assert.equal(f.surface.textContent, '正文');
  assert.equal(f.editor.snapshot().undoDepth, 0);
  assert.match(f.status.textContent, /超出纯文本/);
  assert.equal(f.editor.replaceRange('**'), false);
  assert.equal(f.surface.emit('beforeinput', {inputType: 'formatBold'}).defaultPrevented, true);
});

test('visual Enter and plain paste are transactions; unsupported paste is refused', () => {
  const f = fixture('甲乙'); f.editor.setSurface('visual'); f.selectVisual(1);
  assert.equal(f.surface.emit('beforeinput', {inputType: 'insertParagraph'}).defaultPrevented, true);
  assert.equal(f.input.value, '甲\n乙');
  f.surface.emit('paste', {clipboardData: {getData: () => '丙\r\n丁'}});
  assert.equal(f.input.value, '甲\n丙\n丁乙');
  f.surface.emit('paste', {clipboardData: {getData: () => '<script>bad</script>'}});
  assert.equal(f.input.value, '甲\n丙\n丁乙');
  assert.equal(f.editor.snapshot().undoDepth, 2);
});

test('visual composition keeps active DOM, submits no intermediate transaction, commits once', () => {
  const f = fixture('甲'); f.editor.setSurface('visual'); f.selectVisual(1);
  f.surface.emit('compositionstart');
  f.surface.textContent = '甲拼'; f.selectVisual(2);
  const node = f.surface.firstChild, writes = f.surface.writes;
  f.surface.emit('input', {bubbles: true, isComposing: true});
  assert.equal(f.input.value, '甲拼');
  assert.equal(f.surface.firstChild, node); assert.equal(f.surface.writes, writes);
  assert.equal(f.editor.snapshot().sourceMarkdown, '甲');
  assert.equal(f.editor.snapshot().undoDepth, 0);
  assert.equal(f.editor.setSurface('source'), false);
  assert.equal(f.editor.replaceRange('x'), false);
  assert.equal(f.form.emit('submit').defaultPrevented, true);
  f.surface.textContent = '甲拼音'; f.selectVisual(3);
  f.surface.emit('compositionend');
  assert.equal(f.editor.snapshot().sourceMarkdown, '甲拼音');
  assert.equal(f.editor.snapshot().undoDepth, 1);
  const changes = f.changes();
  f.surface.emit('input', {bubbles: true, isComposing: false});
  assert.equal(f.changes(), changes); // browser's final input is not a second commit
  f.editor.undo(); assert.equal(f.input.value, '甲'); assert.equal(f.input.selectionStart, 1);
});

test('native source edits use history, IME ends as a single edit, draft reset is a boundary', () => {
  const f = fixture('甲'); f.input.setSelectionRange(1, 1);
  f.nativeSource('甲乙'); assert.equal(f.editor.snapshot().undoDepth, 1);
  f.input.emit('compositionstart'); f.input.value = '甲乙拼'; f.input.setSelectionRange(3, 3);
  f.input.emit('input', {bubbles: true, isComposing: true});
  assert.equal(f.editor.snapshot().sourceMarkdown, '甲乙');
  f.input.emit('compositionend'); assert.equal(f.editor.snapshot().undoDepth, 2);
  f.editor.undo(); assert.equal(f.input.value, '甲乙');
  f.editor.reset('恢复'); assert.equal(f.input.value, '恢复');
  assert.equal(f.editor.undo(), false); assert.equal(f.editor.redo(), false);
});

test('preview restores active visual selection; required invalid exposes source', async () => {
  const f = fixture('甲乙丙', true); f.editor.setSurface('visual'); f.selectVisual(3, 1);
  f.toggle.focus(); f.toggle.click();
  assert.equal(f.pending.length, 1);
  f.selectVisual(2, 0); // a later cursor move before the preview response is retained
  f.pending[0].resolve({ok: true, json: async () => ({html: '<p>甲乙丙</p>'})});
  for (let i = 0; i < 8; i++) await Promise.resolve();
  assert.equal(f.region.hidden, true); assert.equal(f.surface.contentEditable, 'false');
  assert.equal(f.toggle.textContent, '返回可视编辑');
  f.toggle.click();
  assert.equal(f.document.activeElement, f.surface);
  assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 2, focus: 0});
  f.editor.setPreviewOnly(true); f.region.hidden = true;
  f.input.emit('invalid');
  assert.equal(f.editor.getSurface(), 'source'); assert.equal(f.region.hidden, false);
  assert.equal(f.label.hidden, false); assert.equal(f.document.activeElement, f.input);
});

test('independent forms/controllers do not share history', () => {
  const a = fixture('甲'), b = fixture('乙');
  a.editor.replaceRange('丙', 1, 1); assert.equal(b.editor.undo(), false);
  assert.equal(b.input.value, '乙');
});

test('unexpected visual elements are rejected instead of merging away DOM line breaks', () => {
  const f = fixture('甲乙'); f.editor.setSurface('visual'); f.selectVisual(2);
  f.surface.textContent = '甲新乙'; f.surface.childElementCount = 1;
  f.surface.emit('input', {bubbles: true});
  assert.equal(f.input.value, '甲乙'); assert.equal(f.editor.snapshot().undoDepth, 0);
  assert.match(f.status.textContent, /未支持的内容结构/);
});

test('empty visual BR placeholder commits deletion once with a zero selection and shared undo', () => {
  const f = fixture('甲乙'); f.editor.setSurface('visual'); f.selectVisual(2, 0);
  f.surface.emit('beforeinput', {inputType: 'deleteContentBackward'});
  const br = new f.Element(); br.tagName = 'BR';
  f.surface.textContent = ''; f.surface.append(br); f.surface.childElementCount = 1;
  f.document.getSelection().setBaseAndExtent(f.surface, 1, f.surface, 1);
  f.surface.emit('input', {bubbles: true});
  assert.equal(f.input.value, ''); assert.equal(f.surface.textContent, '');
  assert.equal(f.surface.childElementCount, 0);
  assert.deepEqual(plain(f.editor.captureSelection()), point(0));
  assert.equal(f.changes(), 1); assert.equal(f.editor.snapshot().undoDepth, 1);
  f.surface.emit('input', {bubbles: true});
  assert.equal(f.changes(), 1); assert.equal(f.editor.snapshot().undoDepth, 1);
  f.editor.undo(); assert.equal(f.input.value, '甲乙');
  assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 2, focus: 0});
  f.editor.redo(); assert.equal(f.input.value, '');
  assert.deepEqual(plain(f.editor.captureSelection()), point(0));
});

for (const structure of ['attributed-br', 'two-brs', 'text-and-br', 'comment-and-br', 'empty-div']) {
  test('empty placeholder exception still rejects ' + structure, () => {
    const f = fixture('甲乙'); f.editor.setSurface('visual'); f.selectVisual(2, 0);
    f.surface.emit('beforeinput', {inputType: 'deleteContentBackward'});
    const element = new f.Element(); element.tagName = structure === 'empty-div' ? 'DIV' : 'BR';
    if (structure === 'attributed-br') element.setAttribute('data-untrusted', '1');
    f.surface.textContent = structure === 'text-and-br' ? '甲' : '';
    f.surface.append(element); f.surface.childElementCount = 1;
    if (structure === 'two-brs') { const extra = new f.Element(); extra.tagName = 'BR'; f.surface.append(extra); f.surface.childElementCount = 2; }
    if (structure === 'comment-and-br') f.surface.append({nodeType: 8, textContent: ''});
    f.document.getSelection().setBaseAndExtent(f.surface, 1, f.surface, 1);
    f.surface.emit('input', {bubbles: true});
    assert.equal(f.input.value, '甲乙'); assert.equal(f.surface.textContent, '甲乙');
    assert.equal(f.editor.snapshot().undoDepth, 0);
    assert.match(f.status.textContent, /未支持的内容结构/);
    assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 2, focus: 0});
  });
}

test('protected visual surface preserves a backward source selection across switches', () => {
  const f = fixture('**受保护正文**'); f.input.setSelectionRange(2, 7, 'backward');
  f.editor.setSurface('visual');
  assert.equal(f.surface.contentEditable, 'false');
  assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 7, focus: 2});
  f.editor.setSurface('source');
  assert.equal(f.input.selectionStart, 2); assert.equal(f.input.selectionEnd, 7);
  assert.equal(f.input.selectionDirection, 'backward');
  assert.equal(f.changes(), 0); assert.equal(f.editor.snapshot().undoDepth, 0);
});

test('undo into protected content retains its backward selection when returning to source', () => {
  const raw = '**受保护正文**', f = fixture(raw);
  f.input.setSelectionRange(2, 7, 'backward');
  assert.equal(f.editor.replaceRange('纯文本', 0, raw.length), true);
  f.editor.setSurface('visual'); f.selectVisual(1);
  assert.equal(f.editor.undo(), true);
  assert.equal(f.input.value, raw); assert.equal(f.surface.contentEditable, 'false');
  // The DOM selection can leave the replaced text node when it becomes read-only.
  f.document.getSelection().setBaseAndExtent(f.document.body, 0, f.document.body, 0);
  f.editor.setSurface('source');
  assert.equal(f.input.selectionStart, 2); assert.equal(f.input.selectionEnd, 7);
  assert.equal(f.input.selectionDirection, 'backward');
  assert.equal(f.editor.snapshot().redoDepth, 1);
});

test('draft epochs increase across repeated same-text resets and remain form-local', () => {
  const f = fixture('正文'), other = fixture('正文');
  assert.equal(f.editor.getDraftEpoch(), 0);
  f.editor.reset('正文'); assert.equal(f.editor.getDraftEpoch(), 1);
  f.editor.reset('别文'); f.editor.reset('正文');
  assert.equal(f.editor.getDraftEpoch(), 3); assert.equal(other.editor.getDraftEpoch(), 0);
  assert.equal(f.editor.snapshot().version, 0); assert.equal(f.editor.snapshot().undoDepth, 0);
});

test('toolbar commands enter shared history; MathLive undo stays in scratch', () => {
  const f = fixture('甲乙'); f.load('editor-math.js');
  f.input.setSelectionRange(0, 1);
  const bold = new f.Element(); bold.dataset.mathTemplate = 'bold';
  bold.closest = key => key === '[data-math-template]' ? bold : null;
  f.toolbar.emit('click', {target: bold});
  assert.equal(f.input.value, '**甲**乙'); assert.equal(f.changes(), 1);
  const undo = new f.Element(); undo.dataset.editorHistory = 'undo';
  undo.closest = key => key === '[data-editor-history]' ? undo : null;
  let scratchUndos = 0;
  const field = new f.Element(); field.closest = key => key === 'math-field' ? field : null;
  field.executeCommand = command => { assert.equal(command, 'undo'); scratchUndos++; };
  f.document.activeElement = field;
  f.toolbar.emit('click', {target: undo});
  assert.equal(scratchUndos, 1); assert.equal(f.input.value, '**甲**乙');
  f.document.activeElement = f.input; f.toolbar.emit('click', {target: undo});
  assert.equal(f.input.value, '甲乙');
});

test('emoji button writes through controller and is undone without native execCommand', async () => {
  const f = fixture('正文');
  const menu = new f.Element(), groups = new f.Element(), grid = new f.Element(), status = new f.Element(), credit = new f.Element();
  menu.fields = {'[data-emoji-groups]': groups, '[data-emoji-grid]': grid, '[data-emoji-status]': status, '[data-emoji-credit]': credit};
  const query = f.document.querySelectorAll;
  f.document.querySelectorAll = key => key === '[data-emoji-menu]' ? [menu] : query(key);
  f.load('editor-emoji.js'); menu.open = true; menu.emit('toggle');
  f.pending[0].resolve({ok: true, json: async () => ({groups: [{name: '常用', items: [{id: 'smile', file: 'smile.png', name: '微笑'}]}]})});
  for (let i = 0; i < 8; i++) await Promise.resolve();
  f.input.setSelectionRange(2, 2); grid.children[0].click();
  assert.equal(f.input.value, '正文:emoji[smile]:'); assert.equal(f.changes(), 1);
  f.editor.undo(); assert.equal(f.input.value, '正文');
});

test('attachment insert writes through controller and preserves attachment metadata on undo', () => {
  const f = fixture('正文'), box = new f.Element(), stored = new f.Element(), pending = new f.Element(), legacy = new f.Element(), list = new f.Element();
  stored.value = JSON.stringify([{id: 'file-' + 'a'.repeat(32), name: '图.png', mediaType: 'image/png'}]);
  pending.value = '[]'; legacy.value = '';
  box.fields = {'[data-file-input]': new f.Element(), '[data-file-ids]': stored, '[data-file-pending]': pending,
    '[data-image-id]': legacy, '[data-file-list]': list, '[data-file-status]': new f.Element()};
  const query = f.document.querySelectorAll;
  f.document.querySelectorAll = key => key === '[data-image-upload]' ? [box] : query(key);
  f.load('file-upload.js'); f.input.setSelectionRange(2, 2);
  list.children[0].children[0].click();
  assert.equal(f.input.value, '正文![图.png](/api/v1/attachments/file-' + 'a'.repeat(32) + '/content)');
  assert.equal(f.changes(), 1); const metadata = stored.value;
  f.editor.undo(); assert.equal(f.input.value, '正文'); assert.equal(stored.value, metadata);
});

test('mention selection inserts through shared history after suggestions arrive', async () => {
  const f = fixture('@lin'), panel = new f.Element(), options = new f.Element(), status = new f.Element();
  panel.fields = {'[data-mention-options]': options, '[data-mention-status]': status};
  const query = f.document.querySelectorAll;
  f.document.querySelectorAll = key => key === '[data-mention-panel]' ? [panel] : query(key);
  f.load('editor-mention.js'); f.input.setSelectionRange(4, 4); f.input.click(); f.elapse();
  f.pending[0].resolve({ok: true, json: async () => ({items: [{handle: 'lin-an', nickname: '林安'}]})});
  for (let i = 0; i < 8; i++) await Promise.resolve();
  options.children[0].click(); assert.equal(f.input.value, '[@lin-an](/users/lin-an) ');
  assert.equal(f.changes(), 1); f.editor.undo(); assert.equal(f.input.value, '@lin');
});

test('confirmed asynchronous quote is one source transaction and undo restores backward selection', async () => {
  const f = fixture('正文');
  const menu = new f.Element(), field = new f.Element(), button = new f.Element(), status = new f.Element();
  menu.fields = {'[data-inline-quote-url]': field, '[data-inline-quote-insert]': button, '[data-inline-quote-status]': status};
  field.value = '/discussions/102?postNumber=3#post-3';
  const query = f.document.querySelectorAll;
  f.document.querySelectorAll = key => key === '[data-inline-quote-menu]' ? [menu] : query(key);
  f.context.location = {origin: 'https://editor.invalid'}; f.context.URL = URL;
  f.load('editor-inline-quote.js');
  f.input.setSelectionRange(0, 1, 'backward'); button.click();
  f.pending[0].resolve({ok: true, json: async () => ({targetState: 'visible', posts: [{postNumber: 3, version: 1}]})});
  for (let i = 0; i < 8; i++) await Promise.resolve();
  assert.equal(f.input.value, ':floor[102:3:1]:正文'); assert.equal(f.changes(), 1);
  assert.equal(f.editor.snapshot().undoDepth, 1);
  f.editor.undo(); assert.equal(f.input.value, '正文');
  assert.equal(f.input.selectionStart, 0); assert.equal(f.input.selectionEnd, 1);
  assert.equal(f.input.selectionDirection, 'backward');
});

for (const resetAt of ['response', 'json']) {
  test('asynchronous quote rejects same-text version-zero draft reset before ' + resetAt, async () => {
    const f = fixture('正文');
    const menu = new f.Element(), field = new f.Element(), button = new f.Element(), status = new f.Element();
    menu.fields = {'[data-inline-quote-url]': field, '[data-inline-quote-insert]': button, '[data-inline-quote-status]': status};
    field.value = '/discussions/102?postNumber=3#post-3';
    const query = f.document.querySelectorAll;
    f.document.querySelectorAll = key => key === '[data-inline-quote-menu]' ? [menu] : query(key);
    f.context.location = {origin: 'https://editor.invalid'}; f.context.URL = URL;
    f.load('editor-inline-quote.js');
    f.input.setSelectionRange(0, 1, 'backward'); button.click();
    const payload = {targetState: 'visible', posts: [{postNumber: 3, version: 1}]};
    let resolveJson;
    if (resetAt === 'json') {
      f.pending[0].resolve({ok: true, json: () => new Promise(resolve => { resolveJson = resolve; })});
      for (let i = 0; i < 8; i++) await Promise.resolve();
      assert.equal(typeof resolveJson, 'function');
    }
    f.editor.reset('正文'); // same content and model version, but a new draft boundary
    f.input.setSelectionRange(0, 1, 'backward');
    const previous = plain(f.editor.snapshot()), changes = f.changes();
    if (resetAt === 'json') resolveJson(payload);
    else f.pending[0].resolve({ok: true, json: async () => payload});
    for (let i = 0; i < 8; i++) await Promise.resolve();
    assert.deepEqual(plain(f.editor.snapshot()), previous);
    assert.equal(f.input.value, '正文'); assert.equal(f.changes(), changes);
    assert.equal(field.value, '/discussions/102?postNumber=3#post-3');
    assert.equal(button.disabled, false); assert.match(status.textContent, /变化|无法插入/);
  });
}

for (const change of ['position', 'direction', 'source', 'version', 'surface']) {
  test('asynchronous quote rejects changed ' + change + ' after await', async () => {
    const f = fixture('正文');
    const menu = new f.Element(), field = new f.Element(), button = new f.Element(), status = new f.Element();
    menu.fields = {'[data-inline-quote-url]': field, '[data-inline-quote-insert]': button, '[data-inline-quote-status]': status};
    field.value = '/discussions/102?postNumber=3#post-3';
    const originalQuery = f.document.querySelectorAll;
    f.document.querySelectorAll = key => key === '[data-inline-quote-menu]' ? [menu] : originalQuery(key);
    f.context.location = {origin: 'https://editor.invalid'}; f.context.URL = URL;
    f.load('editor-inline-quote.js');
    f.input.setSelectionRange(0, 1, 'forward'); button.click();
    assert.equal(f.pending.length, 1);
    if (change === 'position') f.input.setSelectionRange(2, 2);
    if (change === 'direction') f.input.setSelectionRange(0, 1, 'backward');
    if (change === 'source') f.nativeSource('另文');
    if (change === 'version') { f.editor.replaceRange('改', 0, 0); f.editor.undo(); f.input.setSelectionRange(0, 1, 'forward'); }
    if (change === 'surface') f.editor.setSurface('visual');
    const before = f.editor.snapshot();
    f.pending[0].resolve({ok: true, json: async () => ({targetState: 'visible', posts: [{postNumber: 3, version: 1}]})});
    for (let i = 0; i < 8; i++) await Promise.resolve();
    assert.deepEqual(f.editor.snapshot(), before);
    assert.equal(f.input.value.includes(':floor['), false);
    assert.match(status.textContent, /变化|无法插入/);
  });
}

const leafEditor = raw => create(raw, {capability: 'source-leaves-v1'});
const leafFixture = raw => { const f = fixture(raw, false, true); f.editor.setSurface('visual'); return f; };
const typeLeaf = (f, data) => f.surface.emit('beforeinput', {inputType: 'insertText', data});

test('explicit leaf edits preserve raw, backward history and capability after reset', () => {
  const raw = '# 标题\r\n甲 **粗体** $x$乙';
  const e = leafEditor(raw), leaf = e.project().ranges.find(r => r.raw === '粗体');
  assert.equal(e.applyLeaf({leafId: leaf.id, start: leaf.start, end: leaf.end, expected: leaf.raw, text: '新字', before: {anchor: leaf.end, focus: leaf.start}, after: point(leaf.end)}).ok, true);
  assert.equal(e.snapshot().sourceMarkdown, raw.replace('粗体', '新字'));
  assert.deepEqual(e.undo().selection, {anchor: leaf.end, focus: leaf.start});
  assert.equal(e.redo().ok, true);
  e.reset(raw); assert.equal(e.project().capability, 'source-leaves-v1');
});

test('leaf refusal and no-op preserve full snapshot and redo', () => {
  const e = leafEditor('甲😀乙 **粗体**');
  e.apply('甲😀乙 **新字**'); e.undo();
  const leaf = e.project().ranges.find(r => r.kind === 'text'), state = e.snapshot();
  const patch = {leafId: leaf.id, start: leaf.start, end: leaf.end, expected: leaf.raw, text: leaf.raw, before: point(1), after: point(1)};
  assert.equal(e.applyLeaf(patch).changed, false); assert.deepEqual(e.snapshot(), state);
  for (const override of [{leafId: 'fake'}, {leafId: undefined}, {text: '*格式*'}, {text: ''}, {version: 99}, {start: 2}, {end: leaf.end + 1}]) {
    assert.equal(e.applyLeaf({...patch, ...override}).ok, false, JSON.stringify(override));
    assert.deepEqual(e.snapshot(), state);
  }
  assert.equal(e.apply('全篇', {origin: 'projection'}).ok, false);
  assert.deepEqual(e.snapshot(), state);
});

test('safe projection uses heading and whitelisted marks with readonly raw math', () => {
  const raw = '# 标题\r\n**粗体** *斜体* ~~删除~~ [u]下划线[/u] $x$\n\n<script>x</script>';
  const f = leafFixture(raw), nodes = f.leafNodes();
  assert.equal(f.surface.children[0].getAttribute('role'), 'heading');
  assert.equal(f.surface.children[0].getAttribute('aria-level'), '1');
  for (const [text, tag] of [['粗体', 'STRONG'], ['斜体', 'EM'], ['删除', 'DEL'], ['下划线', 'U']]) assert.equal(nodes.find(n => n.textContent === text).tagName, tag);
  assert.equal(nodes.find(n => n.textContent === '$x$').contentEditable, 'false');
  assert.equal(nodes.find(n => n.dataset.editorLeafKind === 'delimiter').hidden, true);
  assert.equal(f.surface.textContent, raw); assert.equal(f.changes(), 0);
  assert.match(f.status.textContent, /换行/);
});

test('single leaf typing shares source history and preserves adjacent CRLF and math', () => {
  const raw = '# 标题\r\n甲😀乙 $x$ **粗体**';
  const f = leafFixture(raw); f.selectLeaf('甲😀乙', 3, 1);
  assert.equal(typeLeaf(f, '新').defaultPrevented, true);
  assert.equal(f.editor.snapshot().sourceMarkdown, raw.replace('😀', '新'));
  assert.equal(f.changes(), 1); assert.equal(f.editor.snapshot().undoDepth, 1);
  f.editor.undo(); assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 9, focus: 7});
  f.editor.setSurface('source'); assert.equal(f.input.selectionDirection, 'backward');
  f.editor.redo(); assert.equal(f.editor.snapshot().sourceMarkdown, raw.replace('😀', '新'));
});

for (const at of [0, 1, 2, 4, 5, 7, 8, 9, 10]) {
  test('logical source position survives hidden delimiter and atom approximation at ' + at, () => {
    const f = fixture('**甲** $x$乙', false, true); f.input.setSelectionRange(at, at);
    f.editor.setSurface('visual'); assert.deepEqual(plain(f.editor.captureSelection()), point(at));
    const state = plain(f.editor.snapshot());
    if (at !== 2 && at !== 9 && at !== 10) { typeLeaf(f, '加'); assert.deepEqual(plain(f.editor.snapshot()), state); }
    f.editor.setSurface('source'); assert.equal(f.input.selectionStart, at);
  });
}

for (const kind of ['math', 'delimiter', 'whitespace', 'newline', 'protected']) {
  test('readonly ' + kind + ' cannot authorize editing', () => {
    const f = leafFixture('甲 $x$ **粗**\n\n<script>x</script>');
    const node = f.leafNodes().find(n => n.dataset.editorLeafKind === kind); assert.ok(node);
    f.document.getSelection().setBaseAndExtent(node.firstChild, 0, node.firstChild, 0);
    const state = plain(f.editor.snapshot()); typeLeaf(f, '加');
    assert.deepEqual(plain(f.editor.snapshot()), state); assert.equal(f.editor.getSurface(), 'visual');
  });
}

test('cross leaf selections, newline, structural paste and complete leaf deletion refuse atomically', () => {
  const f = leafFixture('甲乙 **粗体**'); const state = plain(f.editor.snapshot());
  const a = f.selectLeaf('甲乙', 1), b = f.leafNodes().find(n => n.textContent === '粗体');
  f.document.getSelection().setBaseAndExtent(a.firstChild, 1, b.firstChild, 1); typeLeaf(f, '加');
  assert.deepEqual(plain(f.editor.snapshot()), state);
  f.selectLeaf('甲乙', 1);
  for (const inputType of ['insertParagraph', 'insertLineBreak', 'formatBold', 'insertFromDrop']) assert.equal(f.surface.emit('beforeinput', {inputType}).defaultPrevented, true);
  for (const data of ['\n', '**改**', '<b>x</b>']) { f.surface.emit('paste', {clipboardData: {getData: () => data}}); assert.deepEqual(plain(f.editor.snapshot()), state); }
  f.selectLeaf('甲乙', 2, 0); typeLeaf(f, ''); assert.deepEqual(plain(f.editor.snapshot()), state);
  assert.equal(f.changes(), 0);
});

for (const damage of ['wrapper', 'attribute', 'other-text', 'root-node']) {
  test('native leaf input refuses DOM mutation: ' + damage, () => {
    const f = leafFixture('甲乙 **粗体**'), node = f.selectLeaf('甲乙', 1), state = plain(f.editor.snapshot());
    f.surface.emit('beforeinput', {inputType: 'insertReplacementText'});
    node.textContent = '甲新乙';
    if (damage === 'wrapper') node.append(new f.Element());
    if (damage === 'attribute') node.setAttribute('onclick', 'bad');
    if (damage === 'other-text') f.leafNodes().find(n => n.textContent === '粗体').firstChild.textContent = '篡改';
    if (damage === 'root-node') f.surface.append(new f.Element());
    f.surface.emit('input', {bubbles: true});
    assert.deepEqual(plain(f.editor.snapshot()), state); assert.equal(f.surface.textContent, state.sourceMarkdown);
    assert.equal(f.changes(), 0); assert.equal(f.editor.getSurface(), 'visual');
  });
}

test('native replacement adopts only active direct text children', () => {
  const f = leafFixture('甲乙 **粗体**'), node = f.selectLeaf('甲乙', 1);
  f.surface.emit('beforeinput', {inputType: 'insertReplacementText'});
  node.replaceChildren(f.document.createTextNode('甲新'), f.document.createTextNode('乙'));
  f.document.getSelection().setBaseAndExtent(node.childNodes[1], 0, node.childNodes[1], 0);
  f.surface.emit('input', {bubbles: true});
  assert.equal(f.input.value, '甲新乙 **粗体**'); assert.equal(f.changes(), 1);
  assert.deepEqual(plain(f.editor.captureSelection()), point(2));
  f.surface.emit('input', {bubbles: true}); assert.equal(f.changes(), 1);
});

test('leaf IME mirrors interim draft and commits exactly once', () => {
  const f = leafFixture('甲乙 **粗体**'), node = f.selectLeaf('甲乙', 1);
  f.surface.emit('compositionstart'); node.textContent = '甲拼乙';
  f.document.getSelection().setBaseAndExtent(node.firstChild, 2, node.firstChild, 2);
  f.surface.emit('input', {bubbles: true, isComposing: true});
  assert.equal(f.input.value, '甲拼乙 **粗体**'); assert.equal(f.editor.snapshot().version, 0);
  assert.equal(f.editor.setSurface('source'), false); assert.equal(f.form.emit('submit').defaultPrevented, true);
  node.textContent = '甲拼音乙'; f.document.getSelection().setBaseAndExtent(node.firstChild, 3, node.firstChild, 3);
  f.surface.emit('compositionend'); assert.equal(f.editor.snapshot().undoDepth, 1);
  assert.equal(f.input.value, '甲拼音乙 **粗体**'); const count = f.changes();
  f.surface.emit('input', {bubbles: true}); assert.equal(f.changes(), count);
  f.editor.undo(); assert.equal(f.input.value, '甲乙 **粗体**'); assert.deepEqual(plain(f.editor.captureSelection()), point(1));
});

for (const visual of [false, true]) {
  test('reset rejects late composition end and input in ' + (visual ? 'leaf' : 'source'), () => {
    const f = fixture('甲乙', false, true); if (visual) f.editor.setSurface('visual');
    const element = visual ? f.surface : f.input;
    if (visual) f.selectLeaf('甲乙', 1); else f.input.setSelectionRange(1, 1);
    element.emit('compositionstart'); f.editor.reset('恢复');
    if (visual) f.surface.textContent = '迟到'; else f.input.value = '迟到';
    element.emit('compositionend'); element.emit('input', {bubbles: true});
    assert.equal(f.editor.snapshot().sourceMarkdown, '恢复'); assert.equal(f.input.value, '恢复');
    assert.equal(f.editor.snapshot().undoDepth, 0);
    if (visual) { assert.equal(f.surface.textContent, '恢复'); f.selectLeaf('恢复', 1); typeLeaf(f, '新'); }
    else f.nativeSource('恢复新');
    assert.equal(f.editor.snapshot().undoDepth, 1);
  });
}

test('reset ends mirrored composition lifecycle so preview resumes without a late browser end', () => {
  const f = fixture('甲乙', true, true); f.editor.setSurface('visual'); f.selectLeaf('甲乙', 1);
  let ends = 0; f.input.addEventListener('compositionend', () => ends++);
  f.surface.emit('compositionstart'); f.editor.reset('恢复');
  assert.equal(ends, 1); assert.equal(f.editor.isComposing(), false);
  f.toggle.click(); assert.equal(f.pending.length, 1);
  assert.equal(JSON.parse(f.pending[0].options.body).sourceMarkdown, '恢复');
});

test('normalized textarea preserves CRLF raw and logical backward selection', () => {
  const raw = '# 标题\r\n甲😀乙 $x$';
  const f = fixture('', false, true);
  Object.defineProperty(f.input, 'value', {get() { return this._value; }, set(value) { this._value = value.replace(/\r\n?/g, '\n'); }, configurable: true});
  f.editor.reset(raw); f.input.setSelectionRange(6, 8, 'backward');
  f.editor.setSurface('visual'); assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 9, focus: 7});
  f.selectLeaf('甲😀乙', 3, 1); typeLeaf(f, '新');
  assert.equal(f.editor.snapshot().sourceMarkdown, raw.replace('😀', '新'));
  f.editor.undo(); f.editor.setSurface('source');
  assert.equal(f.input.selectionStart, 6); assert.equal(f.input.selectionEnd, 8);
  f.nativeSource('# 标题\n甲😀乙改 $x$');
  assert.equal(f.editor.snapshot().sourceMarkdown, raw.replace('乙', '乙改'));
  f.input.setSelectionRange(6, 8, 'backward');
  assert.equal(f.editor.replaceRange('**😀**', 6, 8, {anchor: 10, focus: 8}), true);
  assert.equal(f.editor.snapshot().sourceMarkdown, raw.replace('😀乙', '**😀**乙改'));
  assert.deepEqual(plain(f.editor.captureSelection()), {anchor: 11, focus: 9});
  f.editor.undo(); assert.equal(f.editor.snapshot().sourceMarkdown, raw.replace('乙', '乙改'));
});

test('preview updates cannot bless foreign attributes and invalid UTF16 cursor cannot edit', () => {
  const f = leafFixture('甲😀乙 **粗体**');
  f.selectLeaf('甲😀乙', 2); const previous = plain(f.editor.snapshot()); typeLeaf(f, '新');
  assert.deepEqual(plain(f.editor.snapshot()), previous);
  const node = f.selectLeaf('甲😀乙', 1); node.setAttribute('onclick', 'bad');
  f.editor.setPreviewOnly(true); f.editor.setPreviewOnly(false); typeLeaf(f, '新');
  assert.deepEqual(plain(f.editor.snapshot()), previous);
});

test('preview readonly and invalid composition cannot commit leaf text', () => {
  const f = leafFixture('甲乙 **粗体**'); f.selectLeaf('甲乙', 1); f.editor.setPreviewOnly(true);
  assert.equal(typeLeaf(f, '新').defaultPrevented, true); assert.equal(f.editor.snapshot().version, 0);
  assert.equal(f.leafNodes().find(n => n.textContent === '甲乙').contentEditable, 'false');
  f.editor.setPreviewOnly(false); const node = f.selectLeaf('甲乙', 1);
  f.surface.emit('compositionstart'); node.append(new f.Element());
  f.surface.emit('input', {bubbles: true, isComposing: true}); f.surface.emit('compositionend');
  assert.equal(f.editor.snapshot().version, 0); assert.equal(f.input.value, '甲乙 **粗体**');
});

function assertDraftBody(f, body) {
  const keys = Array.from({length: f.localStorage.length}, (_, i) => f.localStorage.key(i));
  assert.equal(keys.length, 2, 'canonical draft and this tab snapshot both exist');
  const snapshot = keys.find(key => key.includes(':snapshot:'));
  assert.ok(snapshot); assert.ok(keys.some(key => !key.includes(':snapshot:')));
  for (const key of keys) {
    const saved = JSON.parse(f.localStorage.getItem(key));
    assert.equal(saved.fields.sourceMarkdown, body, key);
    assert.equal(saved.writer, snapshot); assert.equal(saved.submitted, false);
    assert.deepEqual(saved.unconfirmed, []);
  }
}

function compositionCandidate(f, node, text, at) {
  node.textContent = text;
  f.document.getSelection().setBaseAndExtent(node.firstChild, at, node.firstChild, at);
  f.surface.emit('input', {bubbles: true, isComposing: true});
}

for (const refusal of ['structure', 'foreign DOM', 'with redo']) {
  test('real draft rolls back rejected leaf IME and late input: ' + refusal, () => {
    const raw = '甲乙 **粗体**', f = fixture(raw, false, true, true);
    if (refusal === 'with redo') {
      f.editor.replaceRange('新', 1, 1); f.editor.undo();
    }
    f.editor.setSurface('visual');
    const node = f.selectLeaf('甲乙', 1), previous = plain(f.editor.snapshot());
    f.surface.emit('compositionstart');
    const text = refusal === 'foreign DOM' ? '甲新乙' : '甲**新**乙';
    const candidate = text + ' **粗体**';
    compositionCandidate(f, node, text, text.length - 1);
    assertDraftBody(f, candidate); assert.deepEqual(plain(f.editor.snapshot()), previous);
    assert.equal(f.editor.undo(), false); assert.equal(f.editor.redo(), false);
    if (refusal === 'foreign DOM') {
      node.append(new f.Element());
      f.surface.emit('input', {bubbles: true, isComposing: true});
      assertDraftBody(f, candidate);
    }
    const count = f.changes();
    f.surface.emit('compositionend');
    assert.deepEqual(plain(f.editor.snapshot()), previous);
    assert.equal(f.input.value, raw); assert.equal(f.surface.textContent, raw);
    assert.deepEqual(plain(f.editor.captureSelection()), point(1));
    assertDraftBody(f, raw);
    assert.equal(f.changes(), count + 1, 'one authoritative correction input');
    // A stale browser input may target either the visual leaf or textarea mirror.
    f.surface.textContent = candidate; f.surface.emit('input', {bubbles: true, isComposing: true});
    f.input.value = candidate; f.input.emit('input', {bubbles: true});
    assert.deepEqual(plain(f.editor.snapshot()), previous);
    assert.equal(f.input.value, raw); assert.equal(f.surface.textContent, raw); assertDraftBody(f, raw);
    if (refusal === 'with redo') {
      assert.equal(f.editor.redo(), true); assertDraftBody(f, '甲新乙 **粗体**');
      assert.equal(f.editor.undo(), true); assertDraftBody(f, raw);
    } else {
      assert.equal(previous.version, 0); assert.equal(previous.undoDepth, 0);
      f.selectLeaf('甲乙', 1); typeLeaf(f, '好'); assertDraftBody(f, '甲好乙 **粗体**');
    }
  });
}

test('real draft receives final successful IME once with atomic undo and redo', () => {
  const raw = '甲乙 **粗体**', f = fixture(raw, false, true, true);
  f.editor.setSurface('visual'); const node = f.selectLeaf('甲乙', 1);
  f.surface.emit('compositionstart'); compositionCandidate(f, node, '甲拼乙', 2);
  assertDraftBody(f, '甲拼乙 **粗体**'); assert.equal(f.editor.snapshot().version, 0);
  compositionCandidate(f, node, '甲拼音乙', 3); assertDraftBody(f, '甲拼音乙 **粗体**');
  const count = f.changes(); f.surface.emit('compositionend');
  assert.equal(f.changes(), count + 1); assert.equal(f.editor.snapshot().version, 1);
  assert.equal(f.editor.snapshot().undoDepth, 1); assertDraftBody(f, '甲拼音乙 **粗体**');
  const committed = plain(f.editor.snapshot()); f.surface.emit('input', {bubbles: true});
  assert.deepEqual(plain(f.editor.snapshot()), committed); assert.equal(f.changes(), count + 1);
  assert.equal(f.editor.undo(), true); assertDraftBody(f, raw);
  assert.deepEqual(plain(f.editor.captureSelection()), point(1));
  assert.equal(f.editor.redo(), true); assertDraftBody(f, '甲拼音乙 **粗体**');
  assert.deepEqual(plain(f.editor.captureSelection()), point(3));
});

test('real draft corrects a mirrored IME that ends with unchanged source without consuming redo', () => {
  const raw = '甲乙 **粗体**', f = fixture(raw, false, true, true);
  f.editor.replaceRange('新', 1, 1); f.editor.undo(); f.editor.setSurface('visual');
  const node = f.selectLeaf('甲乙', 1), previous = plain(f.editor.snapshot());
  f.surface.emit('compositionstart'); compositionCandidate(f, node, '甲拼乙', 2);
  assertDraftBody(f, '甲拼乙 **粗体**');
  node.textContent = '甲乙'; f.document.getSelection().setBaseAndExtent(node.firstChild, 1, node.firstChild, 1);
  f.surface.emit('compositionend');
  assert.deepEqual(plain(f.editor.snapshot()), previous); assertDraftBody(f, raw);
  assert.equal(f.editor.redo(), true); assertDraftBody(f, '甲新乙 **粗体**');
});

for (const resetText of ['恢复 **正文**', '甲乙 **粗体**']) {
  test('real draft reset invalidates composing candidate and history: ' + resetText, () => {
    const raw = '甲乙 **粗体**', f = fixture(raw, false, true, true);
    f.editor.replaceRange('新', 1, 1); f.editor.undo(); f.editor.setSurface('visual');
    const node = f.selectLeaf('甲乙', 1);
    f.surface.emit('compositionstart'); compositionCandidate(f, node, '甲拼乙', 2);
    assertDraftBody(f, '甲拼乙 **粗体**'); f.editor.reset(resetText);
    const reset = plain(f.editor.snapshot()); assert.equal(reset.version, 0);
    assert.equal(reset.undoDepth, 0); assert.equal(reset.redoDepth, 0); assertDraftBody(f, resetText);
    f.surface.textContent = '迟到'; f.surface.emit('compositionend'); f.surface.emit('input', {bubbles: true});
    f.input.value = '迟到'; f.input.emit('input', {bubbles: true, isComposing: true});
    assert.deepEqual(plain(f.editor.snapshot()), reset); assert.equal(f.input.value, resetText);
    assert.equal(f.surface.textContent, resetText); assertDraftBody(f, resetText);
    assert.equal(f.editor.undo(), false); assert.equal(f.editor.redo(), false);
    assert.deepEqual(plain(f.editor.captureSelection()), point(0));
  });
}
