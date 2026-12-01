const assert = require('node:assert/strict');
const test = require('node:test');

function mount(mode = 'question', draftChanges = {}, queryChanges = {}) {
  let definition;
  let stored = {
    token: 'session-a', server: 'http://127.0.0.1:8000', generation: 1,
    user: { forumUserId: 'user-a', emailVerified: true },
    drafts: { [mode]: {
      intentId: 'original-intent', sourceMarkdown: '原正文', topicId: '102',
      postNumber: '3', excerpt: '原引用', expectedVersion: '2',
      submissionPending: true, ...draftChanges,
    } },
  };
  let modal;
  let failWrite = false;
  const requests = [];
  const app = { globalData: { apiBase: 'http://127.0.0.1:8000', useFixture: false } };
  global.getApp = () => app;
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync: (key) => key === 'community.session' ? JSON.stringify(stored) : '',
    setStorageSync(key, value) {
      if (failWrite) throw new Error('disk failure');
      if (key === 'community.session') stored = JSON.parse(value);
    },
    showModal(options) { modal = options; },
    request(options) {
      requests.push(options);
      options.success({ statusCode: 200, data: options.method === 'GET'
        ? { found: false } : { topicId: 102, postNumber: 8, state: 'published' } });
    },
  };
  delete require.cache[require.resolve('../pages/composer/index')];
  require('../pages/composer/index');
  const page = Object.assign({}, definition, {
    data: { ...definition.data }, setData(next) { Object.assign(this.data, next); },
  });
  definition.onLoad.call(page, { mode, topicId: '102', postNumber: '3', expectedVersion: '2', ...queryChanges });
  return {
    definition, page, requests, app,
    get stored() { return stored; }, set stored(value) { stored = value; },
    get modal() { return modal; }, set failWrite(value) { failWrite = value; },
    ask() { definition.recoverPendingEdit.call(page); assert.ok(modal); },
    confirm(value = true) { modal.success({ confirm: value, cancel: !value }); },
  };
}

for (const mode of ['question', 'revise']) {
  test(`${mode}: confirmed recovery retains content, target and citation without sending`, () => {
    const m = mount(mode);
    m.ask();
    assert.match(m.modal.content, /可能/);
    assert.match(m.modal.content, /重复/);
    m.confirm();
    const draft = m.stored.drafts[mode];
    assert.equal(draft.sourceMarkdown, '原正文');
    assert.equal(draft.topicId, '102');
    if (mode === 'question') assert.equal(String(draft.postNumber), '3');
    assert.equal(draft.excerpt, '原引用');
    assert.equal(draft.expectedVersion, '2');
    assert.equal(draft.submissionPending, false);
    assert.notEqual(draft.intentId, 'original-intent');
    assert.equal(m.page.data.submissionPending, false);
    assert.equal(m.requests.length, 0);
    const recovered = JSON.stringify(m.stored);
    m.confirm();
    assert.equal(JSON.stringify(m.stored), recovered);
  });

  test(`${mode}: cancel does not change the pending draft`, () => {
    const m = mount(mode);
    const before = JSON.stringify(m.stored);
    m.ask();
    m.confirm(false);
    assert.equal(JSON.stringify(m.stored), before);
    assert.equal(m.page.data.submissionPending, true);
  });

  test(`${mode}: recovered text remains editable on reopening for the same account`, () => {
    const m = mount(mode);
    m.ask();
    m.confirm();
    const next = Object.assign({}, m.definition, {
      data: { ...m.definition.data }, setData(value) { Object.assign(this.data, value); },
    });
    m.definition.onLoad.call(next, { mode, topicId: '102', postNumber: '3', expectedVersion: '2' });
    assert.equal(next.data.sourceMarkdown, '原正文');
    assert.equal(next.data.submissionPending, false);
    assert.notEqual(next.intentId, 'original-intent');
  });

  test(`${mode}: storage failure preserves pending data and does not send`, () => {
    const m = mount(mode);
    const before = JSON.stringify(m.stored);
    m.ask();
    m.failWrite = true;
    m.confirm();
    assert.equal(JSON.stringify(m.stored), before);
    assert.equal(m.page.data.submissionPending, true);
    assert.equal(m.requests.length, 0);
    assert.match(m.page.data.message, /保存|存储/);
  });

  test(`${mode}: delayed confirmation after leaving keeps draft`, () => {
    const m = mount(mode);
    const before = JSON.stringify(m.stored);
    m.ask();
    m.definition.onUnload.call(m.page);
    m.confirm();
    assert.equal(JSON.stringify(m.stored), before);
  });

  test(`${mode}: delayed confirmation cannot change the new account`, () => {
    const m = mount(mode);
    m.ask();
    m.stored = { token: 'session-b', server: 'http://127.0.0.1:8000', generation: 2,
      user: { forumUserId: 'user-b', emailVerified: true }, drafts: { [mode]: { sourceMarkdown: '其他账号' } } };
    const before = JSON.stringify(m.stored);
    m.confirm();
    assert.equal(JSON.stringify(m.stored), before);
  });

  test(`${mode}: delayed confirmation cannot overwrite a newer draft`, () => {
    const m = mount(mode);
    m.ask();
    m.stored.drafts[mode] = { ...m.stored.drafts[mode], intentId: 'newer-intent', sourceMarkdown: '更新后的草稿' };
    const before = JSON.stringify(m.stored);
    m.confirm();
    assert.equal(JSON.stringify(m.stored), before);
    assert.equal(m.requests.length, 0);
  });

  test(`${mode}: delayed confirmation cannot change a different server`, () => {
    const m = mount(mode);
    m.ask();
    m.app.globalData.apiBase = 'http://127.0.0.1:8997';
    const before = JSON.stringify(m.stored);
    m.confirm();
    assert.equal(JSON.stringify(m.stored), before);
  });
}

test('pending reply reopening retains original topic, floor and excerpt instead of new navigation', () => {
  const m = mount('question', {}, { topicId: '101', postNumber: '4', excerpt: encodeURIComponent('其他引用') });
  assert.equal(String(m.page.data.topicId), '102');
  assert.equal(String(m.page.data.postNumber), '3');
  assert.equal(m.page.data.excerpt, '原引用');
});

test('legacy pending reply without saved floor cannot replay a new floor', async () => {
  const m = mount('question', { postNumber: undefined }, { topicId: '101', postNumber: '4' });
  await m.definition.submit.call(m.page);
  assert.ok(m.requests.every((request) => request.method !== 'POST'));
  assert.equal(m.stored.drafts.question.submissionPending, true);
  assert.match(m.page.data.message, /楼层|原楼|核对/);
});

test('submitting a new question saves its original floor for recovery', async () => {
  const m = mount('question', { submissionPending: false });
  global.wx.request = (options) => { m.requests.push(options); options.fail(new Error('offline')); };
  await m.definition.submit.call(m.page);
  assert.equal(String(m.stored.drafts.question.postNumber), '3');
  assert.equal(m.stored.drafts.question.submissionPending, true);
});

test('recovery opened after a server switch does not alter the previous session', () => {
  const m = mount('question');
  const before = JSON.stringify(m.stored);
  m.app.globalData.apiBase = 'http://127.0.0.1:8997';
  m.definition.recoverPendingEdit.call(m.page);
  assert.equal(JSON.stringify(m.stored), before);
  assert.equal(m.modal, undefined);
});
