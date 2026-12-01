const test = require('node:test');
const assert = require('node:assert/strict');

function mount(respond) {
  const session = { token: 'token-a', server: 'http://127.0.0.1:8000', generation: 1,
    user: { forumUserId: 'a', handle: 'alice', emailVerified: true }, drafts: {} };
  let definition;
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: 'http://127.0.0.1:8000' } });
  global.wx = {
    getStorageSync: () => JSON.stringify(session),
    setStorageSync: (_key, value) => Object.assign(session, JSON.parse(value)),
    request(options) {
      Promise.resolve().then(() => respond(options)).then(
        (result) => options.success({ statusCode: result.status || 200, data: result.body }),
        () => options.fail({ errMsg: 'offline' })
      );
    }
  };
  delete require.cache[require.resolve('../pages/me/index')];
  require('../pages/me/index');
  return Object.assign({}, definition, {
    data: { ...definition.data }, displayOwner: 'http://127.0.0.1:8000\u0000a', testSession: session,
    setData(next) { Object.assign(this.data, next); }
  });
}

function normal(url) {
  if (url.endsWith('/me/posts')) return { body: { topics: [], replies: [] } };
  if (url.endsWith('/me/reputation')) return { body: { entries: [], netPoints: 0, publicTrustLevel: 'normal' } };
  if (url.endsWith('/me/notifications')) return { body: { items: [] } };
  if (url.endsWith('/me')) return { body: { nickname: 'Alice', bio: '', researchAreas: [] } };
  return { body: { nickname: 'Alice', publicTrustLevel: 'normal' } };
}

test('partial network failure is distinguishable from empty records and retry restores each section', async () => {
  let offline = true;
  const page = mount(({ url }) => {
    if (offline && (url.endsWith('/me/reputation') || url.endsWith('/me/notifications'))) throw Error('offline');
    return normal(url);
  });
  await page.refresh();
  assert.equal(page.data.postsState, 'ready');
  assert.equal(page.data.reputationState, 'error');
  assert.equal(page.data.notificationsState, 'error');
  assert.equal(page.data.profileState, 'ready');
  offline = false;
  await page.refresh();
  assert.equal(page.data.reputationState, 'ready');
  assert.equal(page.data.notificationsState, 'ready');
  assert.deepEqual(page.data.notifications, []);
});

test('failed posts and failed profile are reported independently while entered profile is retained', async () => {
  const page = mount(({ url }) => {
    if (url.endsWith('/me/posts') || url.endsWith('/me')) throw Error('offline');
    return normal(url);
  });
  page.editNickname({ detail: { value: '未保存的昵称' } });
  await page.refresh();
  assert.equal(page.data.nickname, '未保存的昵称');
  assert.equal(page.data.postsState, 'error');
  assert.equal(page.data.profileState, 'error');
  assert.equal(page.data.reputationState, 'ready');
});

test('a slow refresh cannot overwrite profile edits made while it is in flight', async () => {
  let release;
  const page = mount(({ url }) => url.endsWith('/me/posts')
    ? new Promise((resolve) => { release = resolve; }) : normal(url));
  const refresh = page.refresh();
  await new Promise((resolve) => setImmediate(resolve));
  page.editBio({ detail: { value: '正在编辑的简介' } });
  release(normal('/me/posts'));
  await refresh;
  assert.equal(page.data.bio, '正在编辑的简介');
  assert.equal(page.data.nickname, 'Alice');
  assert.equal(page.data.profileState, 'ready');
});

test('edits made after starting a save survive the save response and reload', async () => {
  let finishSave;
  const page = mount(({ url, method }) => method === 'PUT' && url.endsWith('/me')
    ? new Promise((resolve) => { finishSave = resolve; }) : normal(url));
  await page.refresh();
  page.editBio({ detail: { value: '第一次修改' } });
  const save = page.saveProfile();
  await new Promise((resolve) => setImmediate(resolve));
  page.editBio({ detail: { value: '保存过程中继续编辑' } });
  finishSave({ body: {} });
  await save;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(page.data.bio, '保存过程中继续编辑');
  assert.equal(page.data.nickname, 'Alice');
});

test('switching accounts clears the previous account profile edits', async () => {
  const page = mount(({ url, header }) => {
    if (header.Authorization === 'Bearer token-b' && url.endsWith('/me')) {
      return { body: { nickname: 'Bob', bio: 'B 的简介', researchAreas: [] } };
    }
    return normal(url);
  });
  await page.refresh();
  page.editBio({ detail: { value: 'A 未保存的简介' } });
  Object.assign(page.testSession, { token: 'token-b', generation: 2,
    user: { forumUserId: 'b', handle: 'bob', emailVerified: true } });
  await page.refresh();
  assert.equal(page.data.handle, 'bob');
  assert.equal(page.data.nickname, 'Bob');
  assert.equal(page.data.bio, 'B 的简介');
});

test('a session without a token never shows the signed-in private page', async () => {
  const page = mount(({ url }) => normal(url));
  await page.refresh();
  page.testSession.token = null;
  await page.refresh();
  assert.equal(page.data.signedIn, false);
  assert.equal(page.data.handle, '');
  assert.deepEqual(page.data.notifications, []);
});
