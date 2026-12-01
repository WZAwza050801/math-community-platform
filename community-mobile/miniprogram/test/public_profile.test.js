const test = require('node:test');
const assert = require('node:assert/strict');
const demo = require('../fixtures/demo.json');

function mount(modulePath, session = null) {
  let definition;
  const requests = [];
  const navigation = [];
  const app = { globalData: { apiBase: 'http://local', useFixture: false } };
  global.Page = (page) => { definition = page; };
  global.getApp = () => app;
  global.getCurrentPages = () => [{}, {}];
  global.wx = {
    getStorageSync: () => session ? JSON.stringify(session) : '',
    setStorageSync() {},
    request(options) { requests.push(options); },
    navigateTo({ url }) { navigation.push(url); },
    navigateBack({ delta }) { navigation.push(`back:${delta}`); },
    switchTab({ url }) { navigation.push(url); },
    pageScrollTo() {}
  };
  const path = require.resolve(modulePath);
  delete require.cache[path];
  require(path);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); }
  });
  return { page, requests, navigation, app };
}

test('public profile shows only public fields and links to published contributions', async () => {
  const { page, requests, navigation } = mount('../pages/user/index');
  const pending = page.onLoad({ handle: 'lin-an' });
  assert.equal(requests[0].url, 'http://local/api/v1/users/lin-an');
  requests[0].success({ statusCode: 200, data: {
    handle: 'lin-an', nickname: '林安', bio: '研究数论', researchAreas: ['数论'],
    campusBadge: true, publicTrustLevel: 'normal', email: 'private@example.test', netPoints: -5,
    contributions: [{ topicId: 102, title: '公开主题', hiddenReason: '不得显示' }, { topicId: -1, title: '无效' },
      { topicId: 103, title: '未审核主题', state: 'pending', visibility: 'private' }]
  } });
  await pending;
  assert.equal(page.data.state, 'ready');
  assert.equal(page.data.profile.nickname, '林安');
  assert.deepEqual(page.data.profile.contributions, [{ topicId: 102, title: '公开主题' }]);
  assert.doesNotMatch(JSON.stringify(page.data.profile), /private@example|netPoints|hiddenReason/);
  page.openContribution({ currentTarget: { dataset: { id: 102 } } });
  assert.deepEqual(navigation, ['/pages/discussion/detail?topicId=102&postNumber=1']);
  page.back();
  assert.equal(navigation[1], 'back:1');
});

test('invalid, missing or failed profiles never display stale or fixture data', async () => {
  const invalid = mount('../pages/user/index');
  await invalid.page.onLoad({ handle: '../admin' });
  assert.equal(invalid.requests.length, 0);
  assert.equal(invalid.page.data.profile, null);
  const missing = mount('../pages/user/index');
  const pending = missing.page.onLoad({ handle: 'lin-an' });
  missing.requests[0].success({ statusCode: 404, data: { error: { message: '没有这个用户。' } } });
  await pending;
  assert.equal(missing.page.data.profile, null);
  assert.equal(missing.page.data.state, 'error');
});

test('returning to a profile rechecks it and ignores an old response', async () => {
  const { page, requests } = mount('../pages/user/index');
  const old = page.onLoad({ handle: 'lin-an' });
  page.onShow();
  page.onHide();
  const current = page.onShow();
  requests[1].success({ statusCode: 404, data: { error: { message: '已不可用' } } });
  await current;
  requests[0].success({ statusCode: 200, data: { handle: 'lin-an', nickname: '旧资料', contributions: [] } });
  await old;
  assert.equal(page.data.profile, null);
  assert.equal(page.data.state, 'error');
});

test('a mismatched response or offline fixture cannot impersonate another author', async () => {
  const mismatched = mount('../pages/user/index');
  const pending = mismatched.page.onLoad({ handle: 'lin-an' });
  mismatched.requests[0].success({ statusCode: 200, data: { handle: 'qiao-bei', nickname: '乔北', contributions: [] } });
  await pending;
  assert.equal(mismatched.page.data.profile, null);
  assert.equal(mismatched.page.data.state, 'error');
  const offline = mount('../pages/user/index');
  offline.app.globalData.useFixture = true;
  await offline.page.onLoad({ handle: 'lin-an' });
  assert.equal(offline.requests.length, 0);
  assert.equal(offline.page.data.profile, null);
  assert.match(offline.page.data.message, /离线演示未提供/);
});

test('a response from a previous service cannot populate the public profile', async () => {
  const { page, requests, app } = mount('../pages/user/index');
  const pending = page.onLoad({ handle: 'lin-an' });
  app.globalData.apiBase = 'http://different';
  requests[0].success({ statusCode: 200, data: { handle: 'lin-an', nickname: '旧服务', contributions: [] } });
  await pending;
  assert.equal(page.data.profile, null);
  assert.equal(page.data.state, 'error');
  assert.match(page.data.message, /数据来源已变化/);
});

test('discussion author opens only a currently visible floor and preserves the return stack', async () => {
  const { page, requests, navigation } = mount('../pages/discussion/detail');
  const pending = page.onLoad({ topicId: '102', postNumber: '3' });
  requests[0].success({ statusCode: 200, data: { ...demo.discussion102, targetState: 'visible' } });
  await pending;
  page.openAuthor({ currentTarget: { dataset: { number: 3 } } });
  assert.deepEqual(navigation, ['/pages/user/index?handle=lin-an']);
  page.onHide();
  page.openAuthor({ currentTarget: { dataset: { number: 3 } } });
  assert.equal(navigation.length, 1);
});

test('own profile entry uses the currently authenticated account', () => {
  const session = { token: 'a', server: 'http://local', generation: 1, user: { forumUserId: 'a', handle: 'lin-an' }, drafts: {} };
  const { page, navigation } = mount('../pages/me/index', session);
  page.displayOwner = 'http://local\u0000a';
  page.openPublicProfile();
  assert.deepEqual(navigation, ['/pages/user/index?handle=lin-an']);
});
