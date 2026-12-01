const test = require('node:test');
const assert = require('node:assert/strict');

function mount(respond) {
  let session = { token: 'token-a', server: 'http://127.0.0.1:8000', generation: 1,
    user: { forumUserId: 'a', handle: 'alice', emailVerified: true }, drafts: {} };
  let definition;
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: 'http://127.0.0.1:8000' } });
  global.wx = {
    getStorageSync: () => JSON.stringify(session),
    setStorageSync: (_key, value) => { session = JSON.parse(value); },
    request(options) {
      Promise.resolve().then(() => respond(options)).then(
        (result) => options.success({ statusCode: result.status || 200, data: result.body }),
        () => options.fail({ errMsg: 'offline' })
      );
    }
  };
  delete require.cache[require.resolve('../pages/me/index')];
  require('../pages/me/index');
  const page = Object.assign({}, definition, {
    data: { ...definition.data }, displayOwner: 'http://127.0.0.1:8000\u0000a',
    setData(next) { Object.assign(this.data, next); }
  });
  return { page, getSession: () => session, setSession: (value) => { session = value; } };
}

function normal(url) {
  if (url.endsWith('/me/posts')) return { body: { topics: [], replies: [] } };
  if (url.endsWith('/me/reputation')) return { body: { entries: [], netPoints: 5, publicTrustLevel: 'normal' } };
  if (url.endsWith('/me/notifications')) return { body: { items: [{ id: 'n1', body: '通知' }] } };
  if (url.endsWith('/me')) return { body: { nickname: 'Alice', bio: 'bio', researchAreas: [] } };
  return { body: { nickname: 'Alice', publicTrustLevel: 'normal' } };
}

test('a slow posts request does not hide already available notifications and profile', async () => {
  let releasePosts;
  const calls = [];
  const { page } = mount(({ url }) => {
    calls.push(url);
    if (url.endsWith('/me/posts')) return new Promise((resolve) => { releasePosts = resolve; });
    return normal(url);
  });
  const refresh = page.refresh();
  await new Promise((resolve) => setImmediate(resolve));
  try {
    assert.equal(page.data.postsState, 'loading');
    assert.equal(page.data.notificationsState, 'ready');
    assert.equal(page.data.notifications[0].id, 'n1');
    assert.equal(page.data.profileState, 'ready');
    assert.equal(page.data.nickname, 'Alice');
    assert.ok(calls.length >= 4);
  } finally {
    releasePosts(normal('/me/posts'));
    await refresh;
  }
});

for (const denied of ['/me/posts', '/me/reputation', '/me/notifications', '/me']) {
  test(`a 401 from ${denied} clears private data before another request returns`, async () => {
    let release;
    const slow = denied === '/me/posts' ? '/me/reputation' : '/me/posts';
    const { page, getSession } = mount(({ url }) => {
      if (url.endsWith(denied)) return { status: 401, body: { error: { message: 'expired' } } };
      if (url.endsWith(slow)) return new Promise((resolve) => { release = resolve; });
      return normal(url);
    });
    const refresh = page.refresh();
    await new Promise((resolve) => setImmediate(resolve));
    try {
      assert.equal(page.data.signedIn, false);
      assert.equal(getSession().token, null);
      assert.match(page.data.message, /登录.*失效/);
    } finally {
      if (release) release(normal(slow));
      await refresh;
    }
    assert.equal(page.data.signedIn, false);
    assert.deepEqual(page.data.notifications, []);
  });
}

test('late responses from old account cannot overwrite new account information', async () => {
  let releaseA;
  const { page, setSession } = mount(({ url, header }) => {
    if (header.Authorization === 'Bearer token-a' && url.endsWith('/me/posts')) {
      return new Promise((resolve) => { releaseA = resolve; });
    }
    if (header.Authorization === 'Bearer token-b' && url.endsWith('/me')) {
      return { body: { nickname: 'Bob', bio: 'B 的简介', researchAreas: [] } };
    }
    if (header.Authorization === 'Bearer token-b' && url.endsWith('/me/notifications')) {
      return { body: { items: [{ id: 'b-only', body: 'B 的通知' }] } };
    }
    return normal(url);
  });
  const first = page.refresh();
  await new Promise((resolve) => setImmediate(resolve));
  setSession({ token: 'token-b', server: 'http://127.0.0.1:8000', generation: 2,
    user: { forumUserId: 'b', handle: 'bob', emailVerified: true }, drafts: {} });
  await page.refresh();
  releaseA({ body: { topics: [{ title: 'A 私有主题' }], replies: [] } });
  await first;
  assert.equal(page.data.handle, 'bob');
  assert.equal(page.data.nickname, 'Bob');
  assert.equal(page.data.notifications[0].id, 'b-only');
  assert.deepEqual(page.data.topics, []);
});

test('independent reads retain profile edits and show successful empty records', async () => {
  let finishProfile;
  const { page } = mount(({ url }) => {
    if (url.endsWith('/me')) return new Promise((resolve) => { finishProfile = resolve; });
    if (url.endsWith('/me/notifications')) return { body: { items: [] } };
    return normal(url);
  });
  const refresh = page.refresh();
  await new Promise((resolve) => setImmediate(resolve));
  page.editBio({ detail: { value: '保留我的输入' } });
  finishProfile(normal('/me'));
  await refresh;
  assert.equal(page.data.bio, '保留我的输入');
  assert.equal(page.data.nickname, 'Alice');
  assert.equal(page.data.postsState, 'ready');
  assert.deepEqual(page.data.topics, []);
  assert.equal(page.data.notificationsState, 'ready');
  assert.deepEqual(page.data.notifications, []);
});
