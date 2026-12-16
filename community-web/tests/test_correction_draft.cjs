'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const api = require(path.join(__dirname, '../site_app/static/correction-draft.js'));

function storage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    get length() { return values.size; },
    key(index) { return Array.from(values.keys())[index] || null; },
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) { values.set(key, String(value)); },
    removeItem(key) { values.delete(key); },
    value(key) { return values.get(key); },
    keys() { return Array.from(values.keys()); }
  };
}

function control(value = '') {
  const style = {
    getPropertyValue(name) { return this[name] || ''; },
    getPropertyPriority() { return ''; },
    setProperty(name, next) { this[name] = next; },
    removeProperty(name) { delete this[name]; }
  };
  return {
    value,
    hidden: false,
    textContent: '',
    style,
    listeners: {},
    addEventListener(name, handler) {
      if (!this.listeners[name]) this.listeners[name] = [];
      this.listeners[name].push(handler);
    },
    dispatchEvent(event) {
      event.target = this;
      for (const handler of this.listeners[event.type] || []) handler(event);
      return true;
    },
    click() {
      for (const handler of this.listeners.click || []) handler({type: 'click', preventDefault() {}});
    },
    closest() { return null; },
    getBoundingClientRect() { return {height: 96}; },
    matches() { return false; }
  };
}

function fixture(options = {}) {
  const owner = options.owner || 'lin-an';
  const action = options.action || '/discussions/102/posts/3/correct';
  const source = control(options.source || '服务器最新正文');
  const reason = control(options.reason || '');
  const csrf = control(options.csrf || 'csrf-current');
  const version = control(options.version || '8');
  const intent = control(options.intent || 'intent-current');
  const mathScratch = control(options.mathScratch || '');
  const status = control();
  const panel = control();
  status.closest = selector => selector === '[data-correction-draft-panel]' ? panel : null;
  const actions = control(); actions.hidden = true;
  const summary = control();
  const restore = control();
  const discard = control();
  const receipt = control(); receipt.hidden = true;
  const receiptMessage = control();
  const submit = control();
  submit.type = 'submit';
  submit.matches = selector => selector === ':disabled' ? false : false;
  submit.closest = selector => selector === 'button, input' ? submit : null;
  const fields = {
    '[name="sourceMarkdown"]': source,
    '[name="reason"]': reason,
    '[name="writeCsrf"]': csrf,
    '[name="expectedVersion"]': version,
    '[name="intentId"]': intent,
    '[name="mathScratch"]': mathScratch,
    '[data-correction-draft-panel]': panel,
    '[data-correction-draft-status]': status,
    '[data-correction-draft-actions]': actions,
    '[data-correction-draft-summary]': summary,
    '[data-correction-draft-restore]': restore,
    '[data-correction-draft-discard]': discard,
    '[data-correction-receipt]': receipt,
    '[data-correction-receipt-message]': receiptMessage
  };
  const form = {
    dataset: {draftOwner: owner, draftTopic: '102', draftPost: '3'},
    listeners: {},
    getAttribute(name) { return name === 'action' ? action : null; },
    querySelector(selector) { return fields[selector] || null; },
    contains(target) { return Object.values(fields).includes(target) || target === submit; },
    addEventListener(name, handler) {
      if (!this.listeners[name]) this.listeners[name] = [];
      this.listeners[name].push(handler);
    },
    emit(name, event = {type: name, defaultPrevented: false}) {
      if (typeof event.preventDefault !== 'function') {
        event.preventDefault = function preventDefault() { this.defaultPrevented = true; };
      }
      for (const handler of this.listeners[name] || []) handler(event);
    }
  };
  for (const field of Object.values(fields)) {
    const dispatch = field.dispatchEvent.bind(field);
    field.dispatchEvent = event => {
      const result = dispatch(event);
      if (event.bubbles) form.emit(event.type, event);
      return result;
    };
  }
  submit.form = form;
  const documentListeners = {};
  const doc = {
    readyState: 'complete',
    querySelectorAll(selector) { return selector === '[data-correction-draft]' ? [form] : []; },
    addEventListener(name, handler) {
      if (!documentListeners[name]) documentListeners[name] = [];
      documentListeners[name].push(handler);
    }
  };
  class FakeEvent {
    constructor(type, init = {}) { this.type = type; Object.assign(this, init); }
  }
  const store = options.storage || storage();
  const requests = [];
  const windowListeners = {};
  const timers = new Map();
  let nextTimer = 0;
  const win = {
    localStorage: store,
    crypto: options.crypto || undefined,
    Event: FakeEvent,
    confirm: typeof options.confirm === 'function' ? options.confirm : () => false,
    setTimeout(handler) {
      if (!options.deferTimers) {
        handler();
        return null;
      }
      const id = ++nextTimer;
      timers.set(id, handler);
      return id;
    },
    clearTimeout(id) { timers.delete(id); },
    addEventListener(name, handler) {
      if (!windowListeners[name]) windowListeners[name] = [];
      windowListeners[name].push(handler);
    },
    fetch(url, init) {
      requests.push({url, init});
      if (typeof options.fetch === 'function') return options.fetch(url, init);
      return Promise.resolve({ok: true, json: async () => options.receipt || {found: false}});
    },
    EditorVisual: options.editorVisual || null
  };
  return {doc, win, store, form, source, reason, csrf, version, intent, mathScratch, status,
    panel, actions, summary, restore, discard, receipt, receiptMessage, submit, requests,
    emitWindow(name, event = {type: name}) {
      for (const handler of windowListeners[name] || []) handler(event);
    },
    emitDocument(name, event = {type: name}) {
      for (const handler of documentListeners[name] || []) handler(event);
    },
    flushTimers() {
      for (const [id, handler] of Array.from(timers)) {
        timers.delete(id);
        handler();
      }
    }};
}

function draftRecords(f) {
  const key = api.keyFor(f.form.dataset.draftOwner, f.form.getAttribute('action'));
  return f.store.keys()
    .filter(candidate => candidate === key || candidate.startsWith(key + ':conflict:'))
    .map(candidate => ({key: candidate, record: JSON.parse(f.store.value(candidate))}))
    .sort((left, right) => {
      const time = String(left.record.updatedAt || '').localeCompare(String(right.record.updatedAt || ''));
      if (time) return time;
      return left.key.localeCompare(right.key);
    });
}

function savedRecord(f, sourceMarkdown) {
  const records = draftRecords(f);
  if (sourceMarkdown !== undefined) {
    const match = records.find(item => item.record.sourceMarkdown === sourceMarkdown);
    return match && match.record;
  }
  return records[records.length - 1] && records[records.length - 1].record;
}

test('draft keys isolate the signed-in owner and full correction action', () => {
  const first = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  assert.notEqual(first, api.keyFor('qiao-bei', '/discussions/102/posts/3/correct'));
  assert.notEqual(first, api.keyFor('lin-an', '/discussions/102/posts/2/correct'));
  assert.match(first, /^community:correction-draft:v1:/);
});

test('input saves only editable correction content and safe metadata', () => {
  const f = fixture();
  const [controller] = api.start(f.doc, f.win);
  f.source.value = '用户修改的正文';
  f.reason.value = '修正遗漏条件';
  f.source.dispatchEvent(new f.win.Event('input', {bubbles: true}));
  controller.save();

  assert.equal(f.actions.hidden, false, 'same-page autosave must expose deletion of the saved copy');
  const record = savedRecord(f);
  assert.equal(record.sourceMarkdown, '用户修改的正文');
  assert.equal(record.reason, '修正遗漏条件');
  assert.equal(record.owner, 'lin-an');
  assert.equal(record.action, '/discussions/102/posts/3/correct');
  assert.equal(record.submittedIntent, null);
  assert.equal('writeCsrf' in record, false);
  assert.equal('expectedVersion' in record, false);
  assert.equal('intentId' in record, false);

  f.discard.click();
  assert.equal(savedRecord(f), undefined);
  assert.match(f.status.textContent, /已无其他本机草稿/);
});

test('a stored draft never overwrites server content until explicit restore', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const store = storage({[key]: JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '本机旧正文', reason: '本机旧理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null})});
  const f = fixture({storage: store, source: '服务器第八版', csrf: 'csrf-new', version: '8', intent: 'intent-new'});
  let sourceEvents = 0;
  let reasonEvents = 0;
  f.source.addEventListener('input', () => { sourceEvents++; });
  f.reason.addEventListener('input', () => { reasonEvents++; });

  api.start(f.doc, f.win);
  assert.equal(f.source.value, '服务器第八版');
  assert.equal(f.reason.value, '');
  assert.equal(f.actions.hidden, false);
  assert.match(f.status.textContent, /不会自动覆盖/);

  f.restore.click();
  assert.equal(f.source.value, '本机旧正文');
  assert.equal(f.reason.value, '本机旧理由');
  assert.equal(f.csrf.value, 'csrf-new');
  assert.equal(f.version.value, '8');
  assert.equal(f.intent.value, 'intent-new');
  assert.equal(sourceEvents, 1);
  assert.equal(reasonEvents, 1);
});

test('explicit restore resets shared editor history without changing hidden safety fields', () => {
  let resetTo = null;
  const editor = {reset(value) { resetTo = value; }};
  const f = fixture({editorVisual: {get(form) { assert.equal(form, f.form); return editor; }}});
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  f.store.setItem(key, JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '恢复到编辑器的正文', reason: '恢复理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null}));
  api.start(f.doc, f.win);
  f.restore.click();
  assert.equal(resetTo, '恢复到编辑器的正文');
  assert.equal(f.csrf.value, 'csrf-current');
  assert.equal(f.version.value, '8');
  assert.equal(f.intent.value, 'intent-current');
});

test('a bubbling MathLive input saves the updated hidden formula scratch', () => {
  const f = fixture({deferTimers: true});
  api.start(f.doc, f.win);
  f.mathScratch.value = '\\int_0^1 x\\,dx';
  const mathField = control();
  mathField.matches = selector => selector === 'math-field';

  f.form.emit('input', {type: 'input', bubbles: true, target: mathField});
  f.emitWindow('pagehide');

  assert.equal(savedRecord(f).mathScratch, '\\int_0^1 x\\,dx');
});

test('temporary toolbar input neither creates a draft nor clears a submitted receipt', async () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const submittedRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '已提交正文', reason: '已提交理由',
    mathScratch: '', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: 'intent-submitted'});
  const store = storage({[key]: submittedRaw});
  const f = fixture({storage: store, source: '服务器最新正文', receipt: {
    found: true, kind: 'correction', state: 'pending', topicId: 102, postNumber: 3
  }});
  const [controller] = api.start(f.doc, f.win);
  const quoteUrl = control('https://example.invalid/discussions/102#post-2');

  f.form.emit('input', {type: 'input', bubbles: true, target: quoteUrl});
  await controller.receiptPromise;

  assert.deepEqual(f.store.keys(), [key]);
  assert.equal(f.store.value(key), submittedRaw);
  assert.equal(f.receipt.hidden, false);
  assert.match(f.receiptMessage.textContent, /等待审核/);
});

test('uninserted formula stays isolated until explicit draft restore', () => {
  const first = fixture({mathScratch: ''});
  api.start(first.doc, first.win);
  first.source.value = '带公式的更正正文';
  first.reason.value = '补充计算细节';
  first.mathScratch.value = '\\frac{a}{b}';
  first.mathScratch.dispatchEvent(new first.win.Event('input', {bubbles: true}));

  const saved = savedRecord(first);
  assert.equal(saved.mathScratch, '\\frac{a}{b}');
  assert.equal('writeCsrf' in saved, false);
  assert.equal('expectedVersion' in saved, false);
  assert.equal('intentId' in saved, false);

  const next = fixture({storage: first.store, source: '服务器最新正文', mathScratch: ''});
  let scratchChanges = 0;
  next.mathScratch.addEventListener('change', () => { scratchChanges++; });
  api.start(next.doc, next.win);
  assert.equal(next.mathScratch.value, '', 'stored formula must not silently replace current editor state');

  next.restore.click();
  assert.equal(next.mathScratch.value, '\\frac{a}{b}');
  assert.equal(scratchChanges, 1);
  assert.equal(next.intent.value, 'intent-current');
});

test('discard cancels a pending autosave so the deleted draft stays deleted', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const store = storage({[key]: JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '旧草稿', reason: '旧理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null})});
  const f = fixture({storage: store, deferTimers: true});
  api.start(f.doc, f.win);
  f.source.value = '删除前刚输入的正文';
  f.source.dispatchEvent(new f.win.Event('input', {bubbles: true}));

  f.discard.click();
  f.flushTimers();

  assert.equal(f.store.value(key), undefined);
  assert.match(f.status.textContent, /已删除/);
});

test('pagehide flushes the final pending edit before leaving the page', () => {
  const f = fixture({deferTimers: true});
  api.start(f.doc, f.win);
  f.source.value = '离页前最后一次正文';
  f.reason.value = '离页前最后一次理由';
  f.reason.dispatchEvent(new f.win.Event('input', {bubbles: true}));

  f.emitWindow('pagehide');

  assert.equal(savedRecord(f).sourceMarkdown, '离页前最后一次正文');
  assert.equal(savedRecord(f).reason, '离页前最后一次理由');
});

test('a stale tab cannot restore or delete a newer canonical draft', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const oldRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 A 的旧正文', reason: '旧理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: oldRaw});
  const f = fixture({storage: store});
  api.start(f.doc, f.win);
  const newerRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 B 的新正文', reason: '新理由',
    updatedAt: '2026-12-15T08:05:00.000Z', submittedIntent: null});
  store.setItem(key, newerRaw);

  f.restore.click();
  assert.equal(f.source.value, '服务器最新正文');
  assert.equal(f.reason.value, '');
  assert.match(f.status.textContent, /另一标签页|已变化/);

  f.discard.click();
  assert.equal(store.value(key), newerRaw);
});

test('discard rejected for a changed record keeps the pending autosave for pagehide', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const oldRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 A 的旧正文', reason: '旧理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: oldRaw});
  const f = fixture({storage: store, deferTimers: true});
  api.start(f.doc, f.win);
  f.source.value = '删除被拒后仍需保存的正文';
  f.reason.value = '删除被拒后仍需保存的理由';
  f.source.dispatchEvent(new f.win.Event('input', {bubbles: true}));
  const newerRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 B 的新正文', reason: '新理由',
    updatedAt: '2026-12-15T08:05:00.000Z', submittedIntent: null});
  store.setItem(key, newerRaw);

  f.discard.click();
  assert.equal(store.value(key), newerRaw);
  assert.match(f.status.textContent, /另一标签页|已变化/);
  f.emitWindow('pagehide');

  assert.equal(store.value(key), newerRaw, 'newer canonical draft must not be deleted');
  assert.ok(savedRecord(f, '删除被拒后仍需保存的正文'),
    'the current tab edit must remain recoverable after the rejected discard');
});

test('editing without restoring keeps both drafts recoverable while switching copies', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const firstRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 A 已保存正文', reason: 'A 理由',
    mathScratch: '\\alpha', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: firstRaw});
  const second = fixture({storage: store, source: '服务器正文'});
  const [controller] = api.start(second.doc, second.win);
  second.source.value = '标签页 B 新正文';
  second.reason.value = 'B 理由';

  assert.equal(controller.save(), true);
  assert.equal(JSON.parse(store.value(key)).sourceMarkdown, '标签页 A 已保存正文');
  const conflicts = store.keys().filter(candidate => candidate.startsWith(key + ':conflict:'));
  assert.equal(conflicts.length, 1);
  assert.equal(JSON.parse(store.value(conflicts[0])).sourceMarkdown, '标签页 B 新正文');

  let preservePrompts = 0;
  const reopened = fixture({storage: store, source: '服务器正文', confirm(message) {
    preservePrompts++;
    assert.match(message, /另存.*本机草稿/);
    return true;
  }});
  api.start(reopened.doc, reopened.win);
  reopened.restore.click();
  assert.equal(reopened.source.value, '标签页 B 新正文');
  reopened.discard.click();
  assert.equal(reopened.actions.hidden, false, 'the archived draft remains recoverable after deleting the latest copy');
  assert.match(reopened.status.textContent, /此份.*已删除.*仍有其他本机草稿/);
  reopened.restore.click();
  assert.equal(preservePrompts, 1, 'switching away from current input must disclose that it will be saved');
  assert.equal(reopened.source.value, '标签页 A 已保存正文');
  assert.equal(reopened.reason.value, 'A 理由');
  assert.equal(reopened.mathScratch.value, '\\alpha');
  assert.ok(savedRecord(reopened, '标签页 B 新正文'),
    'restoring the archived draft must preserve the current newer input as another copy');

  reopened.discard.click();
  reopened.restore.click();
  assert.equal(preservePrompts, 2);
  assert.equal(reopened.source.value, '标签页 B 新正文');
  assert.equal(reopened.reason.value, 'B 理由');
  assert.ok(savedRecord(reopened, '标签页 A 已保存正文'),
    'switching back must preserve the other draft as another recoverable copy');
});

test('cancelling restore keeps the pending autosave for pagehide', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const storedRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '待恢复正文', reason: '待恢复理由',
    mathScratch: '', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: storedRaw});
  const f = fixture({storage: store, deferTimers: true, confirm: () => false});
  api.start(f.doc, f.win);
  f.source.value = '拒绝恢复后仍需保存的正文';
  f.reason.value = '拒绝恢复后仍需保存的理由';
  f.source.dispatchEvent(new f.win.Event('input', {bubbles: true}));

  f.restore.click();
  assert.equal(f.source.value, '拒绝恢复后仍需保存的正文');
  assert.match(f.status.textContent, /已取消恢复/);
  f.emitWindow('pagehide');

  assert.ok(savedRecord(f, '拒绝恢复后仍需保存的正文'));
  assert.equal(store.value(key), storedRaw);
});

test('restore keeps current input when archiving it as another copy fails', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const raw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '待恢复正文', reason: '待恢复理由',
    mathScratch: '\\alpha', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: raw});
  const f = fixture({storage: store, confirm: () => true});
  api.start(f.doc, f.win);
  f.source.value = '页面当前正文';
  f.reason.value = '页面当前理由';
  f.mathScratch.value = '\\beta';
  store.setItem = () => { throw new Error('quota'); };

  f.restore.click();

  assert.equal(f.source.value, '页面当前正文');
  assert.equal(f.reason.value, '页面当前理由');
  assert.equal(f.mathScratch.value, '\\beta');
  assert.equal(store.value(key), raw);
  assert.match(f.status.textContent, /存储不可用.*复制/);
});

test('a stale tab keeps its final edit in a recoverable conflict copy', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const firstRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 A 初稿', reason: 'A 理由',
    mathScratch: '', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: firstRaw});
  const stale = fixture({storage: store});
  const [controller] = api.start(stale.doc, stale.win);
  const newerRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '标签页 B 新稿', reason: 'B 理由',
    mathScratch: '', updatedAt: '2026-12-15T08:05:00.000Z', submittedIntent: null});
  store.setItem(key, newerRaw);
  stale.source.value = '标签页 A 离页前正文';
  stale.reason.value = '标签页 A 离页前理由';
  stale.mathScratch.value = '\\alpha+\\beta';

  assert.equal(controller.save(), true);
  assert.equal(store.value(key), newerRaw, 'newer canonical draft must remain untouched');
  const conflictKeys = store.keys().filter(candidate => candidate.startsWith(key + ':conflict:'));
  assert.equal(conflictKeys.length, 1);

  const reopened = fixture({storage: store, source: '服务器正文', intent: 'intent-fresh'});
  api.start(reopened.doc, reopened.win);
  assert.equal(reopened.source.value, '服务器正文');
  assert.equal(reopened.actions.hidden, false);
  reopened.restore.click();
  assert.equal(reopened.source.value, '标签页 A 离页前正文');
  assert.equal(reopened.reason.value, '标签页 A 离页前理由');
  assert.equal(reopened.mathScratch.value, '\\alpha+\\beta');
  assert.equal(reopened.intent.value, 'intent-fresh');
});

test('two restored tabs save to independent snapshot keys under interleaved writes', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const sharedRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '共享草稿', reason: '共享理由',
    mathScratch: '', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null});
  const store = storage({[key]: sharedRaw});
  const first = fixture({storage: store, crypto: {randomUUID: () => 'tab-a'}});
  const second = fixture({storage: store, crypto: {randomUUID: () => 'tab-b'}});
  const [firstController] = api.start(first.doc, first.win);
  const [secondController] = api.start(second.doc, second.win);
  first.restore.click();
  second.restore.click();
  first.source.value = '标签页 A 并发最终稿';
  first.reason.value = 'A 最终理由';
  second.source.value = '标签页 B 并发最终稿';
  second.reason.value = 'B 最终理由';

  const originalSetItem = store.setItem;
  let interleaved = false;
  store.setItem = (candidate, raw) => {
    if (!interleaved) {
      interleaved = true;
      assert.equal(secondController.save(), true);
    }
    originalSetItem.call(store, candidate, raw);
  };

  assert.equal(firstController.save(), true);
  assert.ok(savedRecord(first, '标签页 A 并发最终稿'));
  assert.ok(savedRecord(first, '标签页 B 并发最终稿'));
  assert.equal(store.value(key), sharedRaw, 'restored shared record remains a read-only recovery copy');
});

test('submit pauses when the current draft cannot be saved', () => {
  let prompts = 0;
  const broken = {
    getItem() { return null; },
    setItem() { throw new Error('quota'); },
    removeItem() {}
  };
  const f = fixture({storage: broken, confirm() { prompts++; return false; }});
  api.start(f.doc, f.win);
  const event = {type: 'submit', defaultPrevented: false};

  f.form.emit('submit', event);

  assert.equal(event.defaultPrevented, true);
  assert.equal(prompts, 1);
  assert.match(f.status.textContent, /无法保存.*复制/);
});

test('a prevented submit is not recorded as submitted', async () => {
  const f = fixture({intent: 'intent-blocked'});
  api.start(f.doc, f.win);
  f.form.emit('submit', {type: 'submit', defaultPrevented: true});
  await Promise.resolve();
  assert.equal(savedRecord(f).submittedIntent, null);
});

test('drafts from another owner or correction action are ignored', () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const store = storage({[key]: JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '隔离正文', reason: '隔离理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: null})});
  const otherOwner = fixture({storage: store, owner: 'qiao-bei'});
  const otherPost = fixture({storage: store, action: '/discussions/102/posts/2/correct'});
  api.start(otherOwner.doc, otherOwner.win);
  api.start(otherPost.doc, otherPost.win);
  assert.equal(otherOwner.actions.hidden, true);
  assert.equal(otherPost.actions.hidden, true);
  assert.equal(otherOwner.source.value, '服务器最新正文');
  assert.equal(otherPost.source.value, '服务器最新正文');
});

test('submitted intent is receipt-only and never replaces the fresh form intent', async () => {
  const first = fixture({intent: 'intent-submitted', source: '已提交正文', reason: '已提交理由'});
  api.start(first.doc, first.win);
  first.form.emit('submit');
  await Promise.resolve();
  assert.equal(savedRecord(first).submittedIntent, 'intent-submitted');

  const next = fixture({storage: first.store, intent: 'intent-fresh', source: '服务器仍公开的正文',
    receipt: {found: true, kind: 'correction', state: 'pending', topicId: 102, postNumber: 3}});
  const [controller] = api.start(next.doc, next.win);
  await controller.receiptPromise;
  assert.equal(next.intent.value, 'intent-fresh');
  assert.equal(next.source.value, '服务器仍公开的正文');
  assert.equal(next.requests.length, 1);
  assert.equal(next.requests[0].url, '/api/v1/me/submissions/correction/intent-submitted');
  assert.equal(next.requests[0].init.method, 'GET');
  assert.equal(next.requests[0].init.cache, 'no-store');
  assert.equal(next.receipt.hidden, false);
  assert.match(next.receiptMessage.textContent, /等待审核/);
});

test('restoring a submitted draft cancels an older pending autosave', async () => {
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const submittedRaw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '已提交正文', reason: '已提交理由',
    mathScratch: '', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: 'intent-old'});
  const store = storage({[key]: submittedRaw});
  const f = fixture({storage: store, deferTimers: true, source: '服务器初始正文', receipt: {
    found: true, kind: 'correction', state: 'pending', topicId: 102, postNumber: 3
  }});
  const [controller] = api.start(f.doc, f.win);
  f.source.value = '短暂编辑';
  f.source.dispatchEvent(new f.win.Event('input', {bubbles: true}));
  f.source.value = '服务器初始正文';

  f.restore.click();
  f.flushTimers();
  await controller.receiptPromise;

  assert.deepEqual(store.keys(), [key]);
  assert.equal(store.value(key), submittedRaw);
  assert.equal(f.source.value, '已提交正文');
  assert.equal(f.requests.length, 1);
  assert.equal(f.requests[0].url, '/api/v1/me/submissions/correction/intent-old');
  assert.equal(f.receipt.hidden, true, 'restored content differs from the fresh GET and must not claim its receipt');
  assert.equal(f.receiptMessage.textContent, '');
});

test('a receipt is ignored after discard and when it names another correction', async () => {
  let resolveFetch;
  const response = new Promise(resolve => { resolveFetch = resolve; });
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const raw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '已提交正文', reason: '已提交理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: 'intent-old'});
  const f = fixture({storage: storage({[key]: raw}), fetch() { return response; }});
  const [controller] = api.start(f.doc, f.win);
  f.discard.click();
  resolveFetch({ok: true, json: async () => ({found: true, kind: 'correction', state: 'pending',
    topicId: 999, postNumber: 4})});
  await controller.receiptPromise;

  assert.equal(f.receipt.hidden, true);
  assert.equal(f.receiptMessage.textContent, '');
});

test('editing after submit keeps the prior receipt distinct from the new draft', async () => {
  const first = fixture({intent: 'intent-old', source: '提交正文 A', reason: '提交理由 A'});
  api.start(first.doc, first.win);
  first.form.emit('submit');
  await Promise.resolve();

  const next = fixture({storage: first.store, intent: 'intent-fresh', source: '服务器正文'});
  api.start(next.doc, next.win);
  next.source.value = '后来编辑的正文 B';
  next.reason.value = '后来编辑的理由 B';
  next.source.dispatchEvent(new next.win.Event('input', {bubbles: true}));

  const record = savedRecord(next, '后来编辑的正文 B');
  assert.equal(record.sourceMarkdown, '后来编辑的正文 B');
  assert.equal(record.reason, '后来编辑的理由 B');
  assert.equal(record.submittedIntent, null);
  assert.doesNotMatch(next.status.textContent, /提交内容.*回执/);
});

test('a receipt is not shown after the uninserted formula changes', async () => {
  let resolveFetch;
  const response = new Promise(resolve => { resolveFetch = resolve; });
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const raw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '提交正文 A', reason: '提交理由 A',
    mathScratch: '', updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: 'intent-old'});
  const f = fixture({storage: storage({[key]: raw}), deferTimers: true,
    fetch() { return response; }});
  const [controller] = api.start(f.doc, f.win);
  f.mathScratch.value = '\\gamma';
  f.form.emit('input', {type: 'input', bubbles: true, target: control()});
  resolveFetch({ok: true, json: async () => ({found: true, kind: 'correction', state: 'pending',
    topicId: 102, postNumber: 3})});
  await controller.receiptPromise;

  assert.equal(f.receipt.hidden, true);
  assert.equal(f.receiptMessage.textContent, '');
});

test('a receipt resolving inside the debounce window is not attributed to new edits', async () => {
  let resolveFetch;
  const response = new Promise(resolve => { resolveFetch = resolve; });
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const raw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '提交正文 A', reason: '提交理由 A',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: 'intent-old'});
  const f = fixture({storage: storage({[key]: raw}), deferTimers: true,
    fetch() { return response; }});
  const [controller] = api.start(f.doc, f.win);
  f.source.value = '尚在防抖窗口的新正文 B';
  f.source.dispatchEvent(new f.win.Event('input', {bubbles: true}));
  resolveFetch({ok: true, json: async () => ({found: true, kind: 'correction', state: 'pending',
    topicId: 102, postNumber: 3})});
  await controller.receiptPromise;

  assert.equal(f.receipt.hidden, true);
  assert.equal(f.receiptMessage.textContent, '');
  f.flushTimers();
  assert.equal(savedRecord(f, '尚在防抖窗口的新正文 B').submittedIntent, null);
});

test('a failed receipt lookup cannot overwrite the deleted-draft status', async () => {
  let rejectFetch;
  const response = new Promise((_, reject) => { rejectFetch = reject; });
  const key = api.keyFor('lin-an', '/discussions/102/posts/3/correct');
  const raw = JSON.stringify({schema: 1, owner: 'lin-an',
    action: '/discussions/102/posts/3/correct', sourceMarkdown: '提交正文', reason: '提交理由',
    updatedAt: '2026-12-15T08:00:00.000Z', submittedIntent: 'intent-old'});
  const f = fixture({storage: storage({[key]: raw}), fetch() { return response; }});
  const [controller] = api.start(f.doc, f.win);
  f.discard.click();
  rejectFetch(new Error('offline'));
  await controller.receiptPromise;

  assert.match(f.status.textContent, /已删除/);
  assert.doesNotMatch(f.status.textContent, /仍在/);
});

test('pointer activation freezes and restores the draft panel geometry', () => {
  const f = fixture({deferTimers: true});
  api.start(f.doc, f.win);
  const pointer = {type: 'pointerdown', target: f.submit, isPrimary: true, button: 0, pointerId: 17};
  f.form.emit('pointerdown', pointer);
  assert.equal(f.panel.style.height, '96px');
  assert.equal(f.panel.style.overflow, 'hidden');

  f.emitDocument('pointerup', {type: 'pointerup', pointerId: 17});
  f.flushTimers();
  assert.equal(f.panel.style.height, undefined);
  assert.equal(f.panel.style.overflow, undefined);
});

test('storage failure leaves current input intact and asks the author to copy it', () => {
  const broken = {
    getItem() { throw new Error('denied'); },
    setItem() { throw new Error('denied'); },
    removeItem() { throw new Error('denied'); }
  };
  const f = fixture({storage: broken, source: '当前未保存正文', reason: '当前未保存理由'});
  const [controller] = api.start(f.doc, f.win);
  assert.doesNotThrow(() => controller.save());
  assert.equal(f.source.value, '当前未保存正文');
  assert.equal(f.reason.value, '当前未保存理由');
  assert.match(f.status.textContent, /存储不可用.*复制/);
});
