const test = require('node:test');
const assert = require('node:assert/strict');

let serverNumber = 0;
function setup(response) {
  const server = `http://local-${++serverNumber}`;
  const storage = new Map();
  const a = { token: 'a-token', server, generation: 1, user: { forumUserId: 'a', handle: 'alice' }, drafts: {} };
  storage.set('community.session', JSON.stringify(a));
  const key = (owner, origin, floor) => `community.report.pending.${encodeURIComponent(origin)}.${encodeURIComponent(owner)}.102.${floor}`;
  const data = { topicId: 102, postNumber: 2, ruleCode: 'spam', note: 'test', intentId: 'old' };
  storage.set(key('a', server, 2), data);
  storage.set(key('b', server, 2), data);
  storage.set(key('a', 'http://other', 2), data);
  let definition;
  global.getApp = () => ({ globalData: { apiBase: server } });
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync: (k) => storage.get(k), setStorageSync: (k, v) => storage.set(k, v),
    removeStorageSync: (k) => storage.delete(k), getStorageInfoSync: () => ({ keys: [...storage.keys()] }),
    request: (opts) => response(opts)
  };
  delete require.cache[require.resolve('../pages/me/index')];
  require('../pages/me/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, displayOwner: `${server}\u0000a`, setData(v) { Object.assign(this.data, v); } });
  return { page, storage, key, server };
}

test('confirmed account closure removes only the matching report records', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: 'ok' } }));
  const draftKey = (owner, server) => `community.report.draft.${encodeURIComponent(server)}.${encodeURIComponent(owner)}.102.2`;
  const draft = { topicId: 102, postNumber: 2, ruleCode: '', note: 'unfinished', intentId: 'report-test' };
  x.storage.set(draftKey('a', x.server), draft);
  x.storage.set(draftKey('b', x.server), draft);
  x.storage.set(draftKey('a', 'http://other'), draft);
  const before = JSON.parse(x.storage.get('community.session'));
  before.suspendedDrafts = [
    { owner: 'a', server: x.server, drafts: { proof: { title: 'old A' } } },
    { owner: 'b', server: x.server, drafts: { proof: { title: 'B' } } }
  ];
  x.storage.set('community.session', JSON.stringify(before));
  await x.page.closeAccount();
  assert.equal(x.storage.has(x.key('a', x.server, 2)), false);
  assert.equal(x.storage.has(x.key('b', x.server, 2)), true);
  assert.equal(x.storage.has(x.key('a', 'http://other', 2)), true);
  assert.equal(x.storage.has(draftKey('a', x.server)), false);
  assert.equal(x.storage.has(draftKey('b', x.server)), true);
  assert.equal(x.storage.has(draftKey('a', 'http://other')), true);
  assert.deepEqual(JSON.parse(x.storage.get('community.session')).suspendedDrafts.map((item) => item.owner), ['b']);
});

test('late closure cleans old owner reports without logging out a newer account', async () => {
  let finish;
  const x = setup((opts) => { finish = opts.success; });
  const pending = x.page.closeAccount();
  x.storage.set('community.session', JSON.stringify({ token: 'b-token', server: x.server, generation: 2, user: { forumUserId: 'b' },
    drafts: { proof: { title: 'B current' } }, suspendedDrafts: [
      { owner: 'a', server: x.server, drafts: { proof: { title: 'A old' } } },
      { owner: 'a', server: 'http://other', drafts: { proof: { title: 'A other' } } },
      { owner: 'b', server: x.server, drafts: { proof: { title: 'B old' } } }
    ] }));
  finish({ statusCode: 200, data: { closureId: 'ok' } });
  await pending;
  assert.equal(x.storage.has(x.key('a', x.server, 2)), false);
  assert.equal(JSON.parse(x.storage.get('community.session')).token, 'b-token');
  const b = JSON.parse(x.storage.get('community.session'));
  assert.equal(b.drafts.proof.title, 'B current');
  assert.deepEqual(b.suspendedDrafts.map((item) => item.drafts.proof.title), ['A other', 'B old']);
  assert.equal(x.storage.has(x.key('b', x.server, 2)), true);
});

test('late closure reports a failed stale-account draft cleanup without changing B', async () => {
  let finish;
  const x = setup((opts) => { finish = opts.success; });
  const pending = x.page.closeAccount();
  const b = { token: 'b-token', server: x.server, generation: 2, user: { forumUserId: 'b' },
    drafts: { proof: { title: 'B current' } },
    suspendedDrafts: [{ owner: 'a', server: x.server, drafts: { proof: { title: 'A old' } } }] };
  x.storage.set('community.session', JSON.stringify(b));
  global.wx.setStorageSync = () => { throw new Error('denied'); };
  finish({ statusCode: 200, data: { closureId: 'ok' } });
  await pending;
  assert.deepEqual(JSON.parse(x.storage.get('community.session')), b);
  assert.match(x.page.data.message, /此前已注销账号.*未能全部清除/);
});

test('late closure does not erase a newer replacement record', async () => {
  let finish;
  const x = setup((opts) => { finish = opts.success; });
  const pending = x.page.closeAccount();
  x.storage.set('community.session', JSON.stringify({ token: 'b-token', server: x.server, generation: 2, user: { forumUserId: 'b' }, drafts: {} }));
  const newer = { topicId: 102, postNumber: 2, ruleCode: 'spam', note: 'new', intentId: 'new' };
  x.storage.set(x.key('a', x.server, 2), newer);
  finish({ statusCode: 200, data: { closureId: 'ok' } });
  await pending;
  assert.deepEqual(x.storage.get(x.key('a', x.server, 2)), newer);
});

test('late confirmed closure blocks a newer session for the same closed account', async () => {
  let finish;
  const x = setup((opts) => { finish = opts.success; });
  const pending = x.page.closeAccount();
  const newer = { token: 'new-a-token', server: x.server, generation: 99,
    user: { forumUserId: 'a' }, drafts: { proof: { title: 'new A draft' } } };
  x.storage.set('community.session', JSON.stringify(newer));
  finish({ statusCode: 200, data: { closureId: 'ok' } });
  await pending;
  assert.deepEqual(JSON.parse(x.storage.get('community.session')), newer);
  let definition;
  global.Page = (value) => { definition = value; };
  delete require.cache[require.resolve('../pages/report/index')];
  require('../pages/report/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(v) { Object.assign(this.data, v); } });
  page.onLoad({ topicId: '102', postNumber: '3' });
  await page.submit();
  assert.match(page.data.message, /已注销/);
  assert.equal(x.storage.has(x.key('a', x.server, 3)), false);
});

test('cleanup failure is reported but account session still clears', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: 'ok' } }));
  global.wx.removeStorageSync = () => { throw Error('storage denied'); };
  await x.page.closeAccount();
  assert.equal(JSON.parse(x.storage.get('community.session')).token, null);
  assert.match(x.page.data.message, /举报记录未能全部清除/);
});

test('an unreadable report does not stop deletion of another report', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: 'ok' } }));
  x.storage.set(x.key('a', x.server, 3), { topicId: 102, postNumber: 3, intentId: 'other' });
  const get = global.wx.getStorageSync;
  global.wx.getStorageSync = (key) => {
    if (key === x.key('a', x.server, 2)) throw new Error('read denied');
    return get(key);
  };
  await x.page.closeAccount();
  assert.equal(x.storage.has(x.key('a', x.server, 2)), true);
  assert.equal(x.storage.has(x.key('a', x.server, 3)), false);
  assert.equal(JSON.parse(x.storage.get('community.session')).token, null);
  assert.match(x.page.data.message, /举报记录未能全部清除/);
});

test('a failed deletion does not stop the next deletion', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: 'ok' } }));
  x.storage.set(x.key('a', x.server, 3), { topicId: 102, postNumber: 3, intentId: 'other' });
  const remove = global.wx.removeStorageSync;
  global.wx.removeStorageSync = (key) => {
    if (key === x.key('a', x.server, 2)) throw new Error('delete denied');
    remove(key);
  };
  await x.page.closeAccount();
  assert.equal(x.storage.has(x.key('a', x.server, 2)), true);
  assert.equal(x.storage.has(x.key('a', x.server, 3)), false);
  assert.equal(JSON.parse(x.storage.get('community.session')).token, null);
  assert.match(x.page.data.message, /举报记录未能全部清除/);
});

test('enumeration failure is reported after confirmed closure', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: 'ok' } }));
  global.wx.getStorageInfoSync = () => { throw new Error('cannot enumerate'); };
  await x.page.closeAccount();
  assert.equal(JSON.parse(x.storage.get('community.session')).token, null);
  assert.match(x.page.data.message, /举报记录未能全部清除/);
});

test('session read failure after confirmation is reported', async () => {
  const x = setup((opts) => {
    const get = global.wx.getStorageSync;
    global.wx.getStorageSync = (key) => {
      if (key === 'community.session') throw new Error('session read denied');
      return get(key);
    };
    opts.success({ statusCode: 200, data: { closureId: 'ok' } });
  });
  await x.page.closeAccount();
  assert.match(x.page.data.message, /已注销.*本机资料未能读取或清除/);
});

test('failed closure and logout preserve pending reports', async () => {
  const x = setup((opts) => opts.success({ statusCode: 403, data: {} }));
  await x.page.closeAccount();
  assert.equal(x.storage.has(x.key('a', x.server, 2)), true);
  global.wx.request = (opts) => opts.success({ statusCode: 200, data: { ok: true } });
  await x.page.logout();
  assert.equal(x.storage.has(x.key('a', x.server, 2)), true);
});

test('a whitespace-only closure receipt preserves the session and pending report', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: '   ' } }));
  await x.page.closeAccount();
  assert.match(x.page.data.message, /注销结果尚未确认/);
  assert.equal(JSON.parse(x.storage.get('community.session')).user.forumUserId, 'a');
  assert.equal(x.storage.has(x.key('a', x.server, 2)), true);
});

test('session storage failure before the closure request is reported and preserves reports', async () => {
  const x = setup(() => { throw new Error('request should not run'); });
  const originalGet = global.wx.getStorageSync;
  let sessionReads = 0;
  global.wx.getStorageSync = (key) => {
    if (key === 'community.session' && ++sessionReads === 2) throw new Error('session read failed');
    return originalGet(key);
  };
  await x.page.closeAccount();
  assert.match(x.page.data.message, /注销结果尚未确认/);
  assert.equal(x.storage.has(x.key('a', x.server, 2)), true);
});

test('reporting is blocked while closure for that account is pending', async () => {
  let finish;
  const x = setup((opts) => { finish = opts.success; });
  const closure = x.page.closeAccount();
  let definition;
  global.Page = (value) => { definition = value; };
  delete require.cache[require.resolve('../pages/report/index')];
  require('../pages/report/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(v) { Object.assign(this.data, v); } });
  page.onLoad({ topicId: '102', postNumber: '3' });
  page.choose({ currentTarget: { dataset: { code: 'spam' } } });
  page.edit({ detail: { value: 'new' } });
  await page.submit();
  assert.match(page.data.message, /注销处理中/);
  assert.equal(x.storage.has(x.key('a', x.server, 3)), false);
  finish({ statusCode: 200, data: { closureId: 'ok' } });
  await closure;
});

test('failed closure releases the lock and preserves reports for retry', async () => {
  let calls = 0;
  const x = setup((opts) => { calls++; opts.fail(new Error('offline')); });
  const session = JSON.parse(x.storage.get('community.session'));
  session.generation = 29;
  x.storage.set('community.session', JSON.stringify(session));
  await x.page.closeAccount();
  assert.match(x.page.data.message, /注销结果尚未确认/);
  let definition;
  global.Page = (value) => { definition = value; };
  delete require.cache[require.resolve('../pages/report/index')];
  require('../pages/report/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(v) { Object.assign(this.data, v); } });
  page.onLoad({ topicId: '102', postNumber: '3' });
  page.choose({ currentTarget: { dataset: { code: 'spam' } } });
  page.edit({ detail: { value: 'retry' } });
  await page.submit();
  assert.equal(calls, 2);
  assert.equal(x.storage.has(x.key('a', x.server, 3)), true);
});

test('a confirmed closure with failed session cleanup blocks old-session reports in this process', async () => {
  const x = setup((opts) => opts.success({ statusCode: 200, data: { closureId: 'ok' } }));
  const session = JSON.parse(x.storage.get('community.session'));
  session.generation = 50;
  x.storage.set('community.session', JSON.stringify(session));
  const originalSet = global.wx.setStorageSync;
  global.wx.setStorageSync = (key, value) => {
    if (key === 'community.session') throw new Error('storage unavailable');
    originalSet(key, value);
  };
  await x.page.closeAccount();
  assert.match(x.page.data.message, /已注销.*本机登录状态未能清除/);
  let definition;
  global.Page = (value) => { definition = value; };
  delete require.cache[require.resolve('../pages/report/index')];
  require('../pages/report/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(v) { Object.assign(this.data, v); } });
  page.onLoad({ topicId: '102', postNumber: '3' });
  await page.submit();
  assert.match(page.data.message, /注销处理中/);
  assert.equal(x.storage.has(x.key('a', x.server, 3)), false);
});

test('a pending status lookup cannot post after closure begins', async () => {
  let statusDone;
  let closureDone;
  let reportPosts = 0;
  const x = setup((opts) => {
    if (opts.url.includes('/me/submissions/report/')) statusDone = opts.success;
    else if (opts.url.includes('/account/closure')) closureDone = opts.success;
    else if (opts.url.endsWith('/reports')) reportPosts++;
  });
  const session = JSON.parse(x.storage.get('community.session'));
  session.generation = 80;
  x.storage.set('community.session', JSON.stringify(session));
  let definition;
  global.Page = (value) => { definition = value; };
  delete require.cache[require.resolve('../pages/report/index')];
  require('../pages/report/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(v) { Object.assign(this.data, v); } });
  page.onLoad({ topicId: '102', postNumber: '2' });
  const lookup = page.submit();
  const closure = x.page.closeAccount();
  statusDone({ statusCode: 200, data: { found: false } });
  await lookup;
  assert.equal(reportPosts, 0);
  assert.match(page.data.message, /注销处理中/);
  closureDone({ statusCode: 200, data: { closureId: 'ok' } });
  await closure;
  assert.equal(x.storage.has(x.key('a', x.server, 2)), false);
});
