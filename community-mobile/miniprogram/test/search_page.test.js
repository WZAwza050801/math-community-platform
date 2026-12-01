const test = require('node:test');
const assert = require('node:assert/strict');

function mount(options = {}, fixture = false) {
  let definition;
  const requests = [];
  const navigation = [];
  const app = { globalData: { useFixture: fixture, apiBase: 'http://local' } };
  global.Page = (value) => { definition = value; };
  global.getApp = () => app;
  global.wx = {
    getStorageSync() { return ''; },
    request(options) { requests.push(options); },
    navigateTo(options) { navigation.push(options.url); }
  };
  const path = require.resolve('../pages/search/index');
  delete require.cache[path];
  require(path);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); } });
  page.onLoad(options);
  page.onShow();
  return { page, requests, navigation, app };
}

test('entry chooses the requested valid scope and ignores an invalid one', () => {
  assert.equal(mount({ scope: 'discussion' }).page.data.scope, 'discussion');
  assert.equal(mount({ scope: 'problem' }).page.data.scope, 'problem');
  assert.equal(mount({ scope: '../bad' }).page.data.scope, 'all');
  const fixture = mount({ scope: 'news' }, true);
  assert.equal(fixture.page.data.scope, 'news');
  assert.deepEqual(fixture.page.data.items.map(item => item.kind), ['news']);
});

test('new input cancels older results and exposes the correct news and discussion routes', async () => {
  const { page, requests, navigation } = mount();
  page.edit({ detail: { value: '旧词' } });
  const old = page.submit();
  page.edit({ detail: { value: '新词' } });
  const current = page.submit();
  requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'news', id: 'news-database-id', slug: 'independent-slug', title: '新新闻' },
    { kind: 'discussion', id: '101', title: '新讨论' }
  ], nextCursor: null } });
  await current;
  requests[0].success({ statusCode: 200, data: { items: [{ kind: 'problem', id: 'OLD', title: '旧结果' }] } });
  await old;
  assert.deepEqual(page.data.items.map((item) => item.title), ['新新闻', '新讨论']);
  page.open({ currentTarget: { dataset: { index: 0 } } });
  page.open({ currentTarget: { dataset: { index: 1 } } });
  assert.deepEqual(navigation, ['/pages/news/detail?slug=independent-slug', '/pages/discussion/detail?topicId=101&postNumber=1']);
});

test('search appends the next page and returning rechecks public results', async () => {
  const { page, requests } = mount();
  page.edit({ detail: { value: '数论' } });
  const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [{ kind: 'problem', id: 'Q-A', title: '问题 A' }], nextCursor: 'cursor-1' } });
  await first;
  const next = page.loadMore();
  assert.match(requests[1].url, /cursor=cursor-1/);
  requests[1].success({ statusCode: 200, data: { items: [{ kind: 'problem', id: 'Q-A', title: '问题 A' }, { kind: 'problem', id: 'Q-B', title: '问题 B' }], nextCursor: null } });
  await next;
  assert.deepEqual(page.data.items.map((item) => item.id), ['Q-A', 'Q-B']);
  page.onHide();
  const returned = page.onShow();
  assert.deepEqual(page.data.items, []);
  requests[2].success({ statusCode: 200, data: { items: [], nextCursor: null } });
  await returned;
  assert.equal(page.data.state, 'empty');
});

test('pagination failure retains results and can be retried', async () => {
  const { page, requests } = mount();
  page.edit({ detail: { value: '数论' } });
  const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [{ kind: 'problem', id: 'Q-A', title: '问题 A' }], nextCursor: 'cursor-1' } });
  await first;
  const next = page.loadMore();
  requests[1].success({ statusCode: 503, data: { error: { message: '暂时不可用' } } });
  await next;
  assert.deepEqual(page.data.items.map((item) => item.id), ['Q-A']);
  assert.equal(page.data.nextCursor, 'cursor-1');
  assert.equal(page.data.state, 'ok');
  const retry = page.loadMore();
  requests[2].success({ statusCode: 200, data: { items: [{ kind: 'problem', id: 'Q-B', title: '问题 B' }], nextCursor: null } });
  await retry;
  assert.deepEqual(page.data.items.map((item) => item.id), ['Q-A', 'Q-B']);
});

test('older search responses use the news URL path and reject invalid discussion ids', async () => {
  const { page, requests, navigation } = mount();
  page.edit({ detail: { value: '旧接口' } });
  const pending = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'news', id: 'database-id', publicUrl: 'http://local/news/real%20slug', title: '新闻' },
    { kind: 'discussion', id: '1.5', title: '无效讨论' }
  ], nextCursor: null } });
  await pending;
  page.open({ currentTarget: { dataset: { index: 0 } } });
  page.open({ currentTarget: { dataset: { index: 1 } } });
  assert.deepEqual(navigation, ['/pages/news/detail?slug=real%20slug']);
});

test('an empty filtered page can continue to the next page', async () => {
  const { page, requests } = mount();
  page.edit({ detail: { value: '数论' } });
  const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [], nextCursor: 'cursor-1' } });
  await first;
  assert.match(page.data.message, /继续加载/);
  const next = page.loadMore();
  requests[1].success({ statusCode: 200, data: { items: [{ kind: 'discussion', id: '101', title: '公开讨论' }], nextCursor: null } });
  await next;
  assert.equal(page.data.items[0].title, '公开讨论');
});

test('changing search scope ignores the old response and keeps the scope in pagination and on return', async () => {
  const { page, requests } = mount();
  page.edit({ detail: { value: '数论' } });
  const old = page.submit();
  const current = page.setScope({ currentTarget: { dataset: { scope: 'discussion' } } });
  assert.match(requests[1].url, /scope=discussion/);
  requests[1].success({ statusCode: 200, data: { query: '数论', scope: 'discussion', items: [
    { kind: 'discussion', id: '101', title: '讨论' }
  ], nextCursor: 'next-1' } });
  await current;
  requests[0].success({ statusCode: 200, data: { query: '数论', scope: 'all', items: [
    { kind: 'problem', id: 'OLD', title: '旧问题' }
  ], nextCursor: null } });
  await old;
  assert.deepEqual(page.data.items.map(item => item.title), ['讨论']);
  const next = page.loadMore();
  assert.match(requests[2].url, /scope=discussion/);
  assert.match(requests[2].url, /cursor=next-1/);
  requests[2].success({ statusCode: 200, data: { query: '数论', scope: 'discussion', items: [
    { kind: 'discussion', id: '102', title: '下一条讨论' }
  ], nextCursor: null } });
  await next;
  page.onHide(); const returned = page.onShow();
  assert.match(requests[3].url, /scope=discussion/);
  requests[3].success({ statusCode: 200, data: { query: '数论', scope: 'discussion', items: [], nextCursor: null } });
  await returned;
  assert.equal(page.data.scope, 'discussion');
});

test('a response for a different scope is rejected instead of showing unrelated results', async () => {
  const { page, requests } = mount();
  page.setScope({ currentTarget: { dataset: { scope: 'problem' } } });
  page.edit({ detail: { value: '数论' } });
  const pending = page.submit();
  requests[0].success({ statusCode: 200, data: { query: '数论', scope: 'all', items: [
    { kind: 'discussion', id: '101', title: '不匹配的讨论' }
  ], nextCursor: null } });
  await pending;
  assert.equal(page.data.state, 'error');
  assert.deepEqual(page.data.items, []);
});

test('offline search applies the same kind filter without a network request', async () => {
  const { page, requests } = mount();
  global.getApp = () => ({ globalData: { useFixture: true, apiBase: 'http://local' } });
  page.setScope({ currentTarget: { dataset: { scope: 'news' } } });
  page.edit({ detail: { value: '数论' } });
  await page.submit();
  assert.deepEqual(page.data.items.map(item => item.kind), ['news']);
  assert.equal(requests.length, 0);
});

test('return rechecks pages and restores the first visible result by identity after reordering', async () => {
  const { page, requests, navigation } = mount();
  const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { done([[
      { bottom: 0, dataset: { index: 0 } }, { bottom: 35, dataset: { index: 1 } },
      { bottom: 75, dataset: { index: 2 } }, { bottom: 115, dataset: { index: 3 } }
    ]]); } });
  page.edit({ detail: { value: '数论' } });
  const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: 'A' }, { kind: 'problem', id: 'Q-B', title: 'B' }
  ], nextCursor: 'old-next' } }); await first;
  const more = page.loadMore();
  requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-C', title: 'C' }, { kind: 'problem', id: 'Q-D', title: 'D' }
  ], nextCursor: null } }); await more;
  page.open({ currentTarget: { dataset: { index: 3 } } });
  assert.deepEqual(navigation, ['/pages/problems/detail?uid=Q-D']);
  page.onHide(); const returned = page.onShow();
  requests[2].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-NEW', title: '新增' }
  ], nextCursor: 'new-next' } });
  await new Promise(setImmediate);
  assert.match(requests[3].url, /cursor=new-next/);
  requests[3].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-B', title: 'B 重读' }, { kind: 'problem', id: 'Q-D', title: 'D 重读' }
  ], nextCursor: null } }); await returned;
  assert.deepEqual(page.data.items.map(item => item.id), ['Q-NEW', 'Q-B', 'Q-D']);
  assert.deepEqual(scrolls, ['#search-row-1']);
});

test('return does not restore a withdrawn result or scroll to a different item', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: '即将撤下' }
  ], nextCursor: null } }); await first;
  page.open({ currentTarget: { dataset: { index: 0 } } }); page.onHide();
  const returned = page.onShow();
  requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-B', title: '另一结果' }
  ], nextCursor: null } }); await returned;
  assert.deepEqual(page.data.items.map(item => item.id), ['Q-B']);
  assert.match(page.data.message, /位置.*变化/);
  assert.deepEqual(scrolls, []);
});

test('a late viewport measurement cannot navigate after the query changes', async () => {
  const { page, requests, navigation } = mount(); let finishMeasurement;
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { finishMeasurement = done; } });
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: '问题' }
  ], nextCursor: null } }); await first;
  page.open({ currentTarget: { dataset: { index: 0 } } });
  page.edit({ detail: { value: '其他' } });
  finishMeasurement([[{ bottom: 20, dataset: { index: 0 } }]]);
  assert.deepEqual(navigation, []);
});

test('failed restoration keeps only freshly checked pages and offers to continue', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: 'A' }
  ], nextCursor: 'old-next' } }); await first;
  const more = page.loadMore(); requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-B', title: 'B' }
  ], nextCursor: null } }); await more;
  page.open({ currentTarget: { dataset: { index: 1 } } }); page.onHide();
  const returned = page.onShow(); requests[2].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: 'A 重读' }
  ], nextCursor: 'new-next' } });
  await new Promise(setImmediate);
  requests[3].success({ statusCode: 503, data: { error: { message: '暂时不可用' } } }); await returned;
  assert.deepEqual(page.data.items.map(item => item.title), ['A 重读']);
  assert.equal(page.data.nextCursor, 'new-next');
  assert.match(page.data.message, /无法恢复/);
  assert.deepEqual(scrolls, []);
});

test('a position from another server is never restored', async () => {
  const { page, requests, app } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: '原服务' }
  ], nextCursor: null } }); await first;
  page.open({ currentTarget: { dataset: { index: 0 } } }); page.onHide();
  app.globalData.apiBase = 'http://other'; const returned = page.onShow();
  requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: '新服务' }
  ], nextCursor: null } }); await returned;
  assert.equal(page.data.items[0].title, '新服务');
  assert.deepEqual(scrolls, []);
  assert.doesNotMatch(page.data.message, /位置/);
});

test('same textual id in different kinds restores the correct result', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { done([[{ bottom: 20, dataset: { index: 1 } }]]); } });
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: '101', title: '问题' }, { kind: 'discussion', id: '101', title: '讨论' }
  ], nextCursor: null } }); await first;
  assert.notEqual(page.data.items[0]._searchKey, page.data.items[1]._searchKey);
  page.open({ currentTarget: { dataset: { index: 0 } } }); page.onHide();
  const returned = page.onShow(); requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'discussion', id: '101', title: '讨论' }, { kind: 'problem', id: '101', title: '问题' }
  ], nextCursor: null } }); await returned;
  assert.deepEqual(scrolls, ['#search-row-0']);
});

test('a stalled viewport query falls back to the selected result exactly once', async () => {
  const { page, requests, navigation } = mount(); let finishMeasurement;
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { finishMeasurement = done; } });
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: '问题' }
  ], nextCursor: null } }); await first;
  page.open({ currentTarget: { dataset: { index: 0 } } });
  await new Promise(resolve => setTimeout(resolve, 300));
  finishMeasurement([[{ bottom: 20, dataset: { index: 0 } }]]);
  assert.deepEqual(navigation, ['/pages/problems/detail?uid=Q-A']);
});

test('an expired search cursor is not offered for retry', async () => {
  const { page, requests } = mount();
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: '问题' }
  ], nextCursor: 'expired' } }); await first;
  const more = page.loadMore(); requests[1].success({ statusCode: 409, data: {
    error: { code: 'snapshot_expired', message: '刷新列表' }
  } }); await more;
  assert.equal(page.data.nextCursor, null);
  assert.match(page.data.message, /重新搜索/);
  assert.deepEqual(page.data.items.map(item => item.id), ['Q-A']);
});

test('an expired cursor during return does not offer an impossible retry', async () => {
  const { page, requests } = mount();
  page.edit({ detail: { value: '数论' } }); const first = page.submit();
  requests[0].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: 'A' }
  ], nextCursor: 'old-next' } }); await first;
  const more = page.loadMore(); requests[1].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-B', title: 'B' }
  ], nextCursor: null } }); await more;
  page.open({ currentTarget: { dataset: { index: 1 } } }); page.onHide();
  const returned = page.onShow(); requests[2].success({ statusCode: 200, data: { items: [
    { kind: 'problem', id: 'Q-A', title: 'A 重读' }
  ], nextCursor: 'expired' } }); await new Promise(setImmediate);
  requests[3].success({ statusCode: 409, data: { error: { code: 'snapshot_expired', message: '刷新列表' } } }); await returned;
  assert.deepEqual(page.data.items.map(item => item.title), ['A 重读']);
  assert.equal(page.data.nextCursor, null);
  assert.match(page.data.message, /重新搜索/);
});
