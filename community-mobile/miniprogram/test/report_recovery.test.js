const test = require('node:test');
const assert = require('node:assert/strict');

test('lost report response survives reopening and is checked without resubmission', async () => {
  let definition;
  let session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  const storage = new Map();
  const calls = [];
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    request(options) {
      calls.push(options);
      if (options.method === 'POST') options.fail(new Error('response lost'));
      else options.success({ statusCode: 200, data: { found: true, kind: 'report', reportId: 'rep-1' } });
    }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  function page() {
    return Object.assign({}, definition, {
      data: { ...definition.data },
      setData(value) { Object.assign(this.data, value); }
    });
  }
  const first = page();
  first.onLoad({ topicId: '102', postNumber: '2' });
  first.choose({ currentTarget: { dataset: { code: 'abuse' } } });
  first.edit({ detail: { value: '用户填写的举报说明' } });
  await first.submit();
  assert.equal(first.data.submissionPending, true);
  const reopened = page();
  reopened.onLoad({ topicId: '102', postNumber: '2' });
  assert.equal(reopened.data.submissionPending, true);
  await reopened.submit();
  assert.equal(calls.length, 2);
  assert.equal(calls[1].method, 'GET');
  assert.match(reopened.data.message, /rep-1/);
  assert.equal(reopened.data.ok, true);
  session = { token: 'token-b', server: 'http://local', user: { forumUserId: 'b' }, generation: 2, drafts: {} };
  const other = page();
  other.onLoad({ topicId: '102', postNumber: '2' });
  assert.equal(other.data.note, '');
});

test('unconfirmed report is retried with identical content only after a negative status query', async () => {
  let definition;
  const storage = new Map();
  const calls = [];
  const session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    request(options) {
      calls.push(options);
      if (calls.length === 1) options.fail(new Error('offline'));
      else if (options.method === 'GET') options.success({ statusCode: 200, data: { found: false } });
      else options.success({ statusCode: 200, data: { reportId: 'rep-2' } });
    }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  page.onLoad({ topicId: '102', postNumber: '2' });
  page.choose({ currentTarget: { dataset: { code: 'spam' } } });
  page.edit({ detail: { value: '垃圾信息说明' } });
  await page.submit();
  page.edit({ detail: { value: '不能改动' } });
  await page.submit();
  assert.deepEqual(calls.map((call) => call.method), ['POST', 'GET', 'POST']);
  assert.deepEqual(calls[0].data, calls[2].data);
  assert.equal(page.data.ok, true);
  assert.equal(storage.size, 0);
});

test('storage failure prevents sending and an account switch cannot apply the old response', async () => {
  let definition;
  let session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  let failStorage = true;
  let finish;
  let requests = 0;
  const storage = new Map();
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { if (failStorage) throw new Error('full'); storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    request(options) { requests++; finish = options.success; }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  page.onLoad({ topicId: '102', postNumber: '2' });
  page.choose({ currentTarget: { dataset: { code: 'abuse' } } });
  page.edit({ detail: { value: '仅 A 可查看' } });
  await page.submit();
  assert.equal(requests, 0);
  failStorage = false;
  const first = page.submit();
  await page.submit();
  assert.equal(requests, 1);
  session = { token: 'token-b', server: 'http://local', user: { forumUserId: 'b' }, generation: 2, drafts: {} };
  finish({ statusCode: 200, data: { reportId: 'rep-a' } });
  await first;
  assert.equal(page.data.note, '');
  assert.equal(page.data.ok, false);
  assert.equal(storage.size, 1);
});

test('a late receipt cannot erase a newer pending report on the same floor', async () => {
  let definition;
  const storage = new Map();
  const pending = [];
  const session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    request(options) {
      if (options.method === 'GET') options.success({ statusCode: 200, data: { found: true, reportId: 'rep-old' } });
      else pending.push(options);
    }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = () => Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  const first = page();
  first.onLoad({ topicId: '102', postNumber: '2' });
  first.choose({ currentTarget: { dataset: { code: 'abuse' } } });
  first.edit({ detail: { value: '第一份举报' } });
  const firstRequest = first.submit();
  const recovered = page();
  recovered.onLoad({ topicId: '102', postNumber: '2' });
  await recovered.submit();
  const next = page();
  next.onLoad({ topicId: '102', postNumber: '2' });
  next.choose({ currentTarget: { dataset: { code: 'spam' } } });
  next.edit({ detail: { value: '第二份举报' } });
  const secondRequest = next.submit();
  const newer = [...storage.values()][0];
  pending[0].success({ statusCode: 200, data: { reportId: 'rep-old' } });
  await firstRequest;
  assert.deepEqual([...storage.values()][0], newer);
  pending[1].success({ statusCode: 200, data: { reportId: 'rep-new' } });
  await secondRequest;
  assert.equal(storage.size, 0);
});

test('corrupt report blocks sending until the user explicitly clears the same local record', async () => {
  let definition;
  const session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  const storage = new Map();
  let confirm;
  let requests = 0;
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    showModal(options) { confirm = options.success; },
    request() { requests++; }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const makePage = () => Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  const initial = makePage();
  initial.onLoad({ topicId: '102', postNumber: '2' });
  storage.set(initial.storageKey, { intentId: 'broken' });
  const page = makePage();
  page.onLoad({ topicId: '102', postNumber: '2' });
  assert.equal(page.data.storageCorrupt, true);
  await page.submit();
  assert.equal(requests, 0);
  page.discard();
  confirm({ confirm: false });
  assert.equal(storage.size, 1);
  page.discard();
  confirm({ confirm: true });
  assert.equal(storage.size, 0);
  assert.equal(page.data.storageCorrupt, false);
  assert.equal(page.data.note, '');
});

test('a confirmation cannot discard another account or a newer report', () => {
  let definition;
  let session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  const storage = new Map();
  let confirm;
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    showModal(options) { confirm = options.success; }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  page.onLoad({ topicId: '102', postNumber: '2' });
  storage.set(page.storageKey, { intentId: 'old', topicId: 102, postNumber: 2, ruleCode: 'spam', note: '旧说明' });
  page.ownerLoaded = false;
  page.loadOwner();
  const key = page.storageKey;
  page.discard();
  storage.set(key, { intentId: 'new', topicId: 102, postNumber: 2, ruleCode: 'spam', note: '新说明' });
  confirm({ confirm: true });
  assert.equal(storage.get(key).intentId, 'new');
  page.discard();
  session = { token: 'token-b', server: 'http://local', user: { forumUserId: 'b' }, generation: 2, drafts: {} };
  confirm({ confirm: true });
  assert.equal(storage.get(key).intentId, 'new');
});

test('a rejected recovery can be explicitly discarded without another post', async () => {
  let definition;
  const storage = new Map();
  const session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  let confirm;
  let posts = 0;
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    showModal(options) { confirm = options.success; },
    request(options) {
      if (options.method === 'GET') options.success({ statusCode: 200, data: { found: false } });
      else { posts++; options.success({ statusCode: 422, data: { error: { message: '楼层不可举报' } } }); }
    }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  page.onLoad({ topicId: '102', postNumber: '2' });
  storage.set(page.storageKey, { intentId: 'old', topicId: 102, postNumber: 2, ruleCode: 'spam', note: '旧说明' });
  page.ownerLoaded = false;
  page.loadOwner();
  await page.submit();
  assert.equal(posts, 1);
  assert.equal(page.data.submissionPending, true);
  page.discard();
  confirm({ confirm: true });
  assert.equal(storage.size, 0);
  assert.equal(posts, 1);
});

test('a late receipt cannot cross a change of server', async () => {
  let definition;
  let server = 'http://one';
  let finish;
  const storage = new Map();
  let session = { token: 'token-a', server: 'http://one', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  global.getApp = () => ({ globalData: { apiBase: server } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { if (key === 'community.session') session = JSON.parse(value); else storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    request(options) { finish = options.success; }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  page.onLoad({ topicId: '102', postNumber: '2' });
  page.choose({ currentTarget: { dataset: { code: 'spam' } } });
  page.edit({ detail: { value: '旧服务器说明' } });
  const operation = page.submit();
  server = 'http://two';
  finish({ statusCode: 200, data: { reportId: 'old-server-report' } });
  await operation;
  assert.equal(page.data.note, '');
  assert.equal(page.data.ok, false);
  assert.equal(storage.size, 1);
});

test('an empty stored value is damaged, while a missing key is a fresh form', async () => {
  let definition;
  const storage = new Map();
  const session = { token: 'token-a', server: 'http://local', user: { forumUserId: 'a' }, generation: 1, drafts: {} };
  let requests = 0;
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync(key) { return key === 'community.session' ? JSON.stringify(session) : storage.has(key) ? storage.get(key) : ''; },
    getStorageInfoSync() { return { keys: [...storage.keys()] }; },
    request() { requests++; }
  };
  const modulePath = require.resolve('../pages/report/index');
  delete require.cache[modulePath];
  require(modulePath);
  const makePage = () => Object.assign({}, definition, { data: { ...definition.data }, setData(x) { Object.assign(this.data, x); } });
  const first = makePage();
  first.onLoad({ topicId: '102', postNumber: '2' });
  assert.equal(first.data.storageCorrupt, false);
  storage.set(first.storageKey, '');
  const reopened = makePage();
  reopened.onLoad({ topicId: '102', postNumber: '2' });
  assert.equal(reopened.data.storageCorrupt, true);
  await reopened.submit();
  assert.equal(requests, 0);
});
