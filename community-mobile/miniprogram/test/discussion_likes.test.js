const test = require('node:test');
const assert = require('node:assert/strict');

function setup({ autoLikeRead = true } = {}) {
  let definition;
  let stored = { token: 'token-a', server: 'http://127.0.0.1:8000', generation: 1, user: { forumUserId: 'user-a' } };
  let server = stored.server;
  let storageWrites = 0;
  const requests = [];
  global.Page = value => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: server, useFixture: false } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_key, value) => { storageWrites++; stored = JSON.parse(value); },
    request: options => {
      if (autoLikeRead && options.url.endsWith('/likes')) {
        options.success({ statusCode: 200, data: { topicId: 102, likedPostNumbers: [] } });
      } else requests.push(options);
    },
    navigateTo() {}
  };
  const modulePath = require.resolve('../pages/discussion/detail');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { topicId: 102, postNumber: 3, readVisible: true, readEpoch: 1,
    discussionServer: server, discussionFixture: false,
    discussionIdentity: { token: stored.token, owner: stored.user.forumUserId, generation: stored.generation },
    data: { ...definition.data, targetState: 'visible', posts: [{ postNumber: 3, likeCount: 0 }], readLoading: false },
    setData(value) { Object.assign(this.data, value); } });
  return { page, requests, get storageWrites() { return storageWrites; }, switchAccount() { stored = { ...stored, token: 'token-b', generation: 2, user: { forumUserId: 'user-b' } }; },
    switchServer() { server = 'http://127.0.0.1:8001'; } };
}

const event = desired => ({ currentTarget: { dataset: { number: 3, desired } } });
const reply = (request, body) => request.success({ statusCode: 200, data: body });

test('explicit like and unlike send distinct idempotent desired states', async () => {
  const x = setup();
  let pending = x.page.likeFloor(event('1'));
  assert.equal(x.requests[0].data.desired, true);
  reply(x.requests[0], { liked: true, likeCount: 1 });
  await pending;
  assert.equal(x.page.data.posts[0].likeCount, 1);
  pending = x.page.likeFloor(event('0'));
  assert.equal(x.requests[1].data.desired, false);
  reply(x.requests[1], { liked: false, likeCount: 0 });
  await pending;
  assert.equal(x.page.data.posts[0].likeCount, 0);
  assert.match(x.page.data.notice, /取消/);
});

test('pending and stale responses cannot issue opposite actions or overwrite a new account', async () => {
  for (const change of ['account', 'server', 'hidden']) {
    const x = setup();
    const pending = x.page.likeFloor(event('1'));
    await x.page.likeFloor(event('0'));
    assert.equal(x.requests.length, 1);
    if (change === 'account') x.switchAccount();
    if (change === 'server') x.switchServer();
    if (change === 'hidden') {
      x.page.onHide();
      assert.deepEqual(x.page.data.posts, []);
    }
    reply(x.requests[0], { liked: true, likeCount: 42 });
    await pending;
    if (change === 'hidden') assert.deepEqual(x.page.data.posts, []);
    else assert.equal(x.page.data.posts[0].likeCount, 0);
    assert.equal(x.storageWrites, 0);
  }
});

test('wrong or malformed receipts cannot claim success', async () => {
  const x = setup();
  const pending = x.page.likeFloor(event('0'));
  reply(x.requests[0], { liked: true, likeCount: 1 });
  await pending;
  assert.equal(x.page.data.posts[0].likeCount, 0);
  assert.match(x.page.data.notice, /核对|重试/);
});

test('a lost response does not claim success and the same action may be retried', async () => {
  const x = setup();
  const pending = x.page.likeFloor(event('0'));
  x.requests[0].fail(new Error('network unavailable'));
  await pending;
  assert.equal(x.page.data.posts[0].likeCount, 0);
  assert.match(x.page.data.notice, /重试/);
  const retry = x.page.likeFloor(event('0'));
  assert.equal(x.requests[1].data.desired, false);
  reply(x.requests[1], { liked: false, likeCount: 0 });
  await retry;
  assert.match(x.page.data.notice, /取消/);
});

test('refresh does not allow an opposite action while the old request is unresolved', async () => {
  const x = setup();
  const pending = x.page.likeFloor(event('1'));
  x.page.beginRead();
  x.page.setData({ targetState: 'visible', posts: [{ postNumber: 3, likeCount: 0 }], readLoading: false });
  await x.page.likeFloor(event('0'));
  assert.equal(x.requests.length, 1);
  reply(x.requests[0], { liked: true, likeCount: 1 });
  await pending;
  assert.equal(x.page.data.posts[0].likeCount, 0);
  assert.equal(x.page.data.likeBusy, false);
  const cancel = x.page.likeFloor(event('0'));
  assert.equal(x.requests.length, 2);
  reply(x.requests[1], { liked: false, likeCount: 0 });
  await cancel;
});

test('private like state is read separately and not confused across accounts', async () => {
  const x = setup({ autoLikeRead: false });
  x.page.data.posts.push({ postNumber: 4, likeCount: 0 });
  const pending = x.page.refreshMyLikes();
  assert.match(x.requests[0].url, /\/api\/v1\/me\/discussions\/102\/likes$/);
  reply(x.requests[0], { topicId: 102, likedPostNumbers: [3] });
  await pending;
  assert.equal(x.page.data.likeStatus, 'ready');
  assert.equal(x.page.data.posts[0].myLiked, true);
  assert.equal(x.page.data.posts[1].myLiked, false);
  const old = x.page.refreshMyLikes();
  x.switchAccount();
  reply(x.requests[1], { topicId: 102, likedPostNumbers: [3] });
  await old;
  assert.notEqual(x.page.data.likeStatus, 'ready');
});

test('missing or stale private-state responses never invent an unlike state', async () => {
  const x = setup({ autoLikeRead: false });
  const pending = x.page.refreshMyLikes();
  x.requests[0].success({ statusCode: 404, data: { error: { message: '旧服务' } } });
  await pending;
  assert.equal(x.page.data.likeStatus, 'unavailable');
  assert.equal(x.page.data.posts[0].myLiked, undefined);
  const older = x.page.refreshMyLikes();
  const action = x.page.likeFloor(event('1'));
  reply(x.requests[1], { topicId: 102, likedPostNumbers: [] });
  await older;
  assert.notEqual(x.page.data.likeStatus, 'ready');
  reply(x.requests[2], { liked: true, likeCount: 1 });
  await action;
  assert.equal(x.page.data.likeStatus, 'loading');
  reply(x.requests[3], { topicId: 102, likedPostNumbers: [3] });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(x.page.data.posts[0].myLiked, true);
});

test('a failed stale private read clears loading after account switch', async () => {
  const x = setup({ autoLikeRead: false });
  const pending = x.page.refreshMyLikes();
  x.switchAccount();
  x.requests[0].fail(new Error('network unavailable'));
  await pending;
  assert.equal(x.page.data.likeStatus, 'unavailable');
  assert.equal(x.page.data.posts[0].myLiked, undefined);
});
