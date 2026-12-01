const test = require('node:test');
const assert = require('node:assert/strict');

function setup() {
  let definition;
  const calls = [];
  const app = { globalData: { apiBase: 'http://local', useFixture: false } };
  global.getApp = () => app;
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync() { return ''; },
    request(options) { calls.push(options); },
    navigateTo() {}
  };
  const modulePath = require.resolve('../pages/problems/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(value) { Object.assign(this.data, value); }
  });
  const respond = (index, statusCode, data) => calls[index].success({ statusCode, data });
  return { page, calls, respond, app };
}

test('loads next page once, retains existing problems on failure and retries the same cursor', async () => {
  const { page, calls, respond } = setup();
  const first = page.onLoad();
  respond(0, 200, { items: [{ problemUid: 'Q-A', title: '原问题' }], nextCursor: 'next+/=' });
  await first;
  assert.equal(page.data.nextCursor, 'next+/=');
  const more = page.loadMore();
  await page.loadMore();
  assert.equal(calls.length, 2);
  assert.equal(calls[1].url, 'http://local/api/v1/problems?cursor=next%2B%2F%3D');
  respond(1, 503, { error: { message: '暂时失败' } });
  await more;
  assert.deepEqual(page.data.items.map((item) => item.problemUid), ['Q-A']);
  assert.match(page.data.moreError, /暂时失败/);
  const retry = page.loadMore();
  assert.equal(calls[2].url, calls[1].url);
  respond(2, 200, { items: [{ problemUid: 'Q-A', title: '重复' }, { problemUid: 'Q-B', title: '特例' }], nextCursor: null });
  await retry;
  assert.deepEqual(page.data.items.map((item) => item.problemUid), ['Q-A', 'Q-B']);
  assert.equal(page.data.nextCursor, null);
  assert.equal(page.data.moreError, '');
});

test('refresh and unload suppress older page responses', async () => {
  const { page, calls, respond } = setup();
  const old = page.onLoad();
  const fresh = page.reload();
  respond(1, 200, { items: [{ problemUid: 'Q-NEW', title: '新数据' }], nextCursor: null });
  await fresh;
  respond(0, 200, { items: [{ problemUid: 'Q-OLD', title: '旧数据' }], nextCursor: null });
  await old;
  assert.deepEqual(page.data.items.map((item) => item.problemUid), ['Q-NEW']);
  const late = page.reload();
  page.onUnload();
  respond(2, 200, { items: [{ problemUid: 'Q-LATE', title: '退出后的数据' }], nextCursor: null });
  await late;
  assert.deepEqual(page.data.items, []);
  assert.equal(calls.length, 3);
});

test('malformed page and repeated cursor never appear as a successful or endless list', async () => {
  const { page, respond } = setup();
  const bad = page.onLoad();
  respond(0, 200, { items: 'invalid', nextCursor: null });
  await bad;
  assert.equal(page.data.state, 'error');
  const reload = page.reload();
  respond(1, 200, { items: [{ problemUid: 'Q-A', title: '问题' }], nextCursor: 'same' });
  await reload;
  const more = page.loadMore();
  respond(2, 200, { items: [], nextCursor: 'same' });
  await more;
  assert.equal(page.data.nextCursor, null);
  assert.match(page.data.moreError, /刷新/);
});

test('expired snapshots clear the old list and offer a fresh reload', async () => {
  const { page, respond } = setup();
  const first = page.onLoad();
  respond(0, 200, { items: [{ problemUid: 'Q-A', title: '可能已变化' }], nextCursor: 'old-cursor' });
  await first;
  const more = page.loadMore();
  respond(1, 409, { error: { code: 'snapshot_expired', message: '刷新列表' } });
  await more;
  assert.equal(page.data.state, 'error');
  assert.deepEqual(page.data.items, []);
  assert.match(page.data.message, /刷新/);
  const refresh = page.reload();
  respond(2, 200, { items: [{ problemUid: 'Q-NEW', title: '新数据' }], nextCursor: null });
  await refresh;
  assert.equal(page.data.items[0].problemUid, 'Q-NEW');
});

test('a changed server cannot append to the previous server list', async () => {
  const { page, calls, respond, app } = setup();
  const first = page.onLoad();
  respond(0, 200, { items: [{ problemUid: 'Q-A', title: '旧服务器数据' }], nextCursor: 'cursor' });
  await first;
  app.globalData.apiBase = 'http://new';
  await page.loadMore();
  assert.equal(calls.length, 1);
  assert.equal(page.data.state, 'error');
  assert.deepEqual(page.data.items, []);
  const refresh = page.reload();
  assert.equal(calls[1].url, 'http://new/api/v1/problems');
  respond(1, 200, { items: [{ problemUid: 'Q-NEW', title: '新服务器数据' }], nextCursor: null });
  await refresh;
  assert.equal(page.data.items[0].problemUid, 'Q-NEW');
});

test('a problem from a later page opens its own permanent identifier', async () => {
  const { page, respond } = setup();
  let target = '';
  global.wx.navigateTo = ({ url }) => { target = url; };
  const first = page.onLoad();
  respond(0, 200, { items: [{ problemUid: 'Q-A', title: '原问题' }], nextCursor: 'next' });
  await first;
  const more = page.loadMore();
  respond(1, 200, { items: [{ problemUid: 'Q-B', title: '特例' }], nextCursor: null });
  await more;
  page.open({ currentTarget: { dataset: { uid: page.data.items[1].problemUid } } });
  assert.equal(target, '/pages/problems/detail?uid=Q-B');
});
