const test = require('node:test');
const assert = require('node:assert/strict');

function mount() {
  let definition;
  const requests = [], navigations = [];
  const app = { globalData: { apiBase: 'http://local', useFixture: false } };
  global.getApp = () => app;
  global.Page = value => { definition = value; };
  global.wx = { getStorageSync: () => '', request: options => requests.push(options),
    navigateTo: options => navigations.push(options.url) };
  const modulePath = require.resolve('../pages/community/index'); delete require.cache[modulePath]; require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value) { Object.assign(this.data, value); } });
  return { page, requests, navigations, app };
}
const groups = [{ name: '合成分类', communities: [{ name: '数论', slug: 'number-theory' }] }];

test('lists actual public communities and opens only an item in the current result', async () => {
  const { page, requests, navigations } = mount(); const first = page.onLoad(); page.onShow();
  requests[0].success({ statusCode: 200, data: { groups } }); await first;
  assert.equal(page.data.state, 'ok');
  page.open({ currentTarget: { dataset: { slug: 'unlisted' } } }); assert.deepEqual(navigations, []);
  page.open({ currentTarget: { dataset: { slug: 'number-theory' } } });
  assert.equal(navigations[0], '/pages/community/detail?slug=number-theory');
});

test('return and server changes never restore an old or withdrawn community list', async () => {
  const { page, requests, navigations, app } = mount(); const first = page.onLoad(); page.onShow();
  page.onHide(); const next = page.onShow(); requests[1].success({ statusCode: 200, data: { groups: [] } }); await next;
  requests[0].success({ statusCode: 200, data: { groups } }); await first;
  assert.equal(page.data.state, 'empty'); assert.deepEqual(page.data.groups, []);
  const reload = page.reload(); app.globalData.apiBase = 'http://other';
  requests[2].success({ statusCode: 200, data: { groups } }); await reload;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.groups, []);
  page.open({ currentTarget: { dataset: { slug: 'number-theory' } } }); assert.deepEqual(navigations, []);
});

test('malformed data is an error and fixture mode uses the same selected community objects', async () => {
  const m = mount(); const first = m.page.onLoad(); m.page.onShow();
  m.requests[0].success({ statusCode: 200, data: { groups: [{ name: 'bad', communities: [{ name: 'bad', slug: '../bad' }] }] } }); await first;
  assert.equal(m.page.data.state, 'error'); assert.deepEqual(m.page.data.groups, []);
  const f = mount(); f.app.globalData.useFixture = true; await f.page.onLoad(); f.page.onShow();
  assert.equal(f.page.data.state, 'ok'); assert.equal(f.requests.length, 0);
});

test('changing server after loading prevents navigation using the old community list', async () => {
  const { page, requests, navigations, app } = mount(); const first = page.onLoad(); page.onShow();
  requests[0].success({ statusCode: 200, data: { groups } }); await first;
  app.globalData.apiBase = 'http://other'; page.open({ currentTarget: { dataset: { slug: 'number-theory' } } });
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.groups, []); assert.deepEqual(navigations, []);
});

test('direction groups collapse, block hidden entries, and keep their state after return', async () => {
  const { page, requests, navigations } = mount(); const first = page.onLoad(); page.onShow();
  requests[0].success({ statusCode: 200, data: { groups } }); await first;
  assert.equal(page.data.groups[0].expanded, true);
  page.toggleGroup({ currentTarget: { dataset: { name: '合成分类' } } });
  assert.equal(page.data.groups[0].expanded, false);
  page.open({ currentTarget: { dataset: { slug: 'number-theory' } } }); assert.deepEqual(navigations, []);
  page.onHide(); const refreshed = page.onShow();
  requests[1].success({ statusCode: 200, data: { groups } }); await refreshed;
  assert.equal(page.data.groups[0].expanded, false);
  page.toggleGroup({ currentTarget: { dataset: { name: '合成分类' } } });
  page.open({ currentTarget: { dataset: { slug: 'number-theory' } } });
  assert.equal(navigations[0], '/pages/community/detail?slug=number-theory');
});

test('fold choices do not transfer to a different server and duplicate directions fail closed', async () => {
  const { page, requests, app } = mount(); const first = page.onLoad(); page.onShow();
  requests[0].success({ statusCode: 200, data: { groups } }); await first;
  page.toggleGroup({ currentTarget: { dataset: { name: '合成分类' } } });
  app.globalData.apiBase = 'http://other'; const refreshed = page.reload();
  requests[1].success({ statusCode: 200, data: { groups } }); await refreshed;
  assert.equal(page.data.groups[0].expanded, true);
  const duplicate = page.reload(); requests[2].success({ statusCode: 200, data: { groups: [...groups, ...groups] } }); await duplicate;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.groups, []);
});
