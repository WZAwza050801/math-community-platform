const test = require('node:test');
const assert = require('node:assert/strict');

function mount() {
  let definition;
  let session = { token: 'token-a', server: 'http://local', generation: 1,
    user: { forumUserId: 'a', handle: 'alice' }, drafts: {} };
  const requests = [];
  const navigation = [];
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.wx = {
    getStorageSync: () => JSON.stringify(session),
    setStorageSync: (_key, value) => { session = JSON.parse(value); },
    request(options) { requests.push(options); },
    navigateTo(options) { navigation.push(options.url); }
  };
  delete require.cache[require.resolve('../pages/me/index')];
  require('../pages/me/index');
  const page = Object.assign({}, definition, {
    data: { ...definition.data, signedIn: true, notificationsState: 'ready',
      notifications: [{ id: 'ntf-one', topicId: 102, postNumber: 3, body: '通知', read: false }] },
    displayOwner: 'http://local\u0000a',
    setData(next) { Object.assign(this.data, next); }
  });
  return { page, requests, navigation, get session() { return session; }, set session(value) { session = value; } };
}

const click = () => ({ currentTarget: { dataset: { id: 'ntf-one', topic: 102, post: 3 } } });

test('correction review receipt opens private correction history after read', async () => {
  const m = mount();
  const pending = m.page.openNotice(click());
  assert.match(m.requests[0].url, /\/read\?includeTargetType=true$/);
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'correction_review' } });
  await pending;
  assert.equal(m.page.data.notifications[0].read, true);
  assert.deepEqual(m.navigation, ['/pages/correction/index?history=1']);
});

test('submission review refreshes and locates private publication records', async () => {
  const m = mount();
  const scrolls = [];
  let refreshes = 0;
  m.page.refresh = async () => { refreshes++; };
  global.wx.pageScrollTo = (options) => scrolls.push(options.selector);
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'submission_review' } });
  await pending;
  assert.equal(m.page.data.notifications[0].read, true);
  assert.equal(refreshes, 1);
  assert.deepEqual(scrolls, ['#my-publications']);
  assert.deepEqual(m.navigation, []);
});

test('reply review refreshes and locates the private reply section', async () => {
  const m = mount();
  const scrolls = [];
  let refreshes = 0;
  m.page.refresh = async () => { refreshes++; };
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'reply_review' } });
  await pending;
  assert.equal(m.page.data.notifications[0].read, true);
  assert.equal(refreshes, 1);
  assert.deepEqual(scrolls, ['#my-replies']);
  assert.deepEqual(m.navigation, []);
});

test('reply review fallback names the correct section even during refresh', async () => {
  const m = mount();
  m.page.refresh = async () => { await new Promise(resolve => setImmediate(resolve)); m.page.setData({message: ''}); };
  global.wx.pageScrollTo = ({fail}) => fail();
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'reply_review' } });
  await pending;
  await new Promise(resolve => setImmediate(resolve));
  assert.match(m.page.data.noticeTargetMessage, /我的回复/);
});

test('submission review scroll failure gives a manual destination', async () => {
  const m = mount();
  m.page.refresh = async () => { await new Promise(resolve => setImmediate(resolve)); m.page.setData({ message: '' }); };
  global.wx.pageScrollTo = ({ fail }) => fail();
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'submission_review' } });
  await pending;
  await new Promise(resolve => setImmediate(resolve));
  assert.match(m.page.data.noticeTargetMessage, /我的发表/);
});

test('late submission review receipt does not scroll after leaving', async () => {
  const m = mount();
  let scrolled = false;
  global.wx.pageScrollTo = () => { scrolled = true; };
  const pending = m.page.openNotice(click());
  m.page.onHide();
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'submission_review' } });
  await pending;
  assert.equal(scrolled, false);
});

test('late submission review receipt does not scroll for a different account', async () => {
  const m = mount();
  let scrolled = false;
  global.wx.pageScrollTo = () => { scrolled = true; };
  const pending = m.page.openNotice(click());
  m.session = { token: 'token-b', server: 'http://local', generation: 2,
    user: { forumUserId: 'b', handle: 'bob' }, drafts: {} };
  m.page.displayOwner = 'http://local\u0000b';
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'submission_review' } });
  await pending;
  assert.equal(scrolled, false);
});

test('unknown target type is not routed to an unrelated floor', async () => {
  const m = mount();
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'future-private-kind' } });
  await pending;
  assert.deepEqual(m.navigation, []);
  assert.match(m.page.data.message, /目标.*无法识别/);
});

test('correction history navigation failure keeps the confirmed read and offers retry', async () => {
  const m = mount();
  global.wx.navigateTo = ({ fail }) => setImmediate(fail);
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true, targetType: 'correction_review' } });
  await pending;
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(m.page.data.notifications[0].read, true);
  assert.match(m.page.data.message, /已读.*无法打开更正记录.*重试/);
});

test('network failure does not silently navigate and allows retry', async () => {
  const m = mount();
  const pending = m.page.openNotice(click());
  m.requests[0].fail({ errMsg: 'offline' });
  await pending;
  assert.deepEqual(m.navigation, []);
  assert.match(m.page.data.message, /未确认|重试/);
  const retry = m.page.openNotice(click());
  m.requests[1].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await retry;
  assert.deepEqual(m.navigation, ['/pages/discussion/detail?topicId=102&postNumber=3']);
});

test('repeated clicks send one request and use the displayed target', async () => {
  const m = mount();
  const first = m.page.openNotice({ currentTarget: { dataset: { id: 'ntf-one', topic: 999, post: 9 } } });
  const second = m.page.openNotice(click());
  assert.equal(m.requests.length, 1);
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await Promise.all([first, second]);
  assert.deepEqual(m.navigation, ['/pages/discussion/detail?topicId=102&postNumber=3']);
  assert.equal(m.page.data.notifications[0].read, true);
});

test('an invalid receipt is not treated as read', async () => {
  const m = mount();
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'other', read: true } });
  await pending;
  assert.deepEqual(m.navigation, []);
  assert.equal(m.page.data.notifications[0].read, false);
  assert.match(m.page.data.message, /未确认|重试/);
});

test('a later navigation failure reports that the notice was read but the page did not open', async () => {
  const m = mount();
  global.wx.navigateTo = ({ fail }) => setImmediate(fail);
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await pending;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(m.page.data.notifications[0].read, true);
  assert.match(m.page.data.message, /已读.*无法打开/);
});

test('a notice with no target is marked read without navigation', async () => {
  const m = mount();
  m.page.data.notifications[0].topicId = null;
  m.page.data.notifications[0].postNumber = null;
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await pending;
  assert.deepEqual(m.navigation, []);
  assert.match(m.page.data.message, /通知已读/);
});

test('a notice with an invalid target is not routed to another floor', async () => {
  const m = mount();
  m.page.data.notifications[0].postNumber = -1;
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await pending;
  assert.deepEqual(m.navigation, []);
  assert.match(m.page.data.message, /目标楼层无法识别/);
});

test('a response arriving after leaving does not navigate', async () => {
  const m = mount();
  const pending = m.page.openNotice(click());
  m.page.onHide();
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await pending;
  assert.deepEqual(m.navigation, []);
});

test('expired login clears private information and retains the draft', async () => {
  const m = mount();
  m.session.drafts = { proof: { title: '未提交草稿' } };
  const pending = m.page.openNotice(click());
  m.requests[0].success({ statusCode: 401, data: { error: { message: '失效' } } });
  await pending;
  assert.deepEqual(m.navigation, []);
  assert.equal(m.session.token, null);
  assert.equal(m.page.data.signedIn, false);
  assert.equal(m.session.suspendedDrafts[0].drafts.proof.title, '未提交草稿');
});

test('old account response cannot unlock or navigate a newer account request', async () => {
  const m = mount();
  const old = m.page.openNotice(click());
  m.session = { token: 'token-b', server: 'http://local', generation: 2,
    user: { forumUserId: 'b', handle: 'bob' }, drafts: {} };
  m.page.displayOwner = 'http://local\u0000b';
  m.page.setData({ notificationsState: 'ready', notifications: [{ id: 'ntf-b', topicId: 103, postNumber: 2, read: false }] });
  const eventB = { currentTarget: { dataset: { id: 'ntf-b', topic: 103, post: 2 } } };
  const current = m.page.openNotice(eventB);
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await old;
  assert.deepEqual(m.navigation, []);
  const duplicate = m.page.openNotice(eventB);
  assert.equal(m.requests.length, 2);
  m.requests[1].success({ statusCode: 200, data: { id: 'ntf-b', read: true } });
  await Promise.all([current, duplicate]);
  assert.deepEqual(m.navigation, ['/pages/discussion/detail?topicId=103&postNumber=2']);
});

test('an older notification list cannot undo a confirmed read', async () => {
  const m = mount();
  const mark = m.page.openNotice(click());
  const refresh = m.page.refresh();
  const find = (suffix) => m.requests.find((r) => r.url.endsWith(suffix));
  find('/me/posts').success({ statusCode: 200, data: { topics: [], replies: [] } });
  find('/me/reputation').success({ statusCode: 200, data: { entries: [], netPoints: 0 } });
  find('/me').success({ statusCode: 200, data: { nickname: 'Alice', researchAreas: [] } });
  find('/users/alice').success({ statusCode: 200, data: { nickname: 'Alice', contributions: [] } });
  m.requests[0].success({ statusCode: 200, data: { id: 'ntf-one', read: true } });
  await mark;
  find('/me/notifications').success({ statusCode: 200, data: { items: [{ id: 'ntf-one', topicId: 102, postNumber: 3, read: false }] } });
  await refresh;
  assert.equal(m.page.data.notifications[0].read, true);
});
