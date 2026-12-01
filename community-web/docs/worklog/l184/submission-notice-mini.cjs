const assert = require('node:assert/strict');
const path = require('node:path');
const origin = 'http://127.0.0.1:18926';

async function main() {
  const login = await fetch(origin + '/api/v1/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email: 'lin.an@campus.example', password: 'fixture-password'})});
  const auth = await login.json();
  let session = {token: auth.token, user: auth.user, server: origin, generation: 1, drafts: {}};
  const list = await fetch(origin + '/api/v1/me/notifications', {headers: {Authorization: `Bearer ${auth.token}`}});
  const notice = (await list.json()).items.find(item => item.body === '主题审核有了结果。');
  assert.ok(notice);
  let definition;
  const scrolls = [], navigations = [];
  global.Page = value => { definition = value; };
  global.getApp = () => ({globalData: {apiBase: origin}});
  global.wx = {
    getStorageSync: () => JSON.stringify(session),
    setStorageSync: (_key, value) => { session = JSON.parse(value); },
    pageScrollTo: options => scrolls.push(options.selector),
    navigateTo: options => navigations.push(options.url),
    request(options) {
      fetch(options.url, {method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined})
        .then(async response => options.success({statusCode: response.status, data: await response.json()}))
        .catch(error => options.fail({errMsg: error.message}));
    },
  };
  require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/pages/me/index.js'));
  const page = Object.assign({}, definition, {data: {...definition.data, signedIn: true,
    notificationsState: 'ready', notifications: [notice]}, displayOwner: `${origin}\u0000${auth.user.forumUserId}`,
    setData(value) { Object.assign(this.data, value); }});
  await page.openNotice({currentTarget: {dataset: {id: notice.id}}});
  const deadline = Date.now() + 5000;
  while (page.data.postsState === 'loading' && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual(scrolls, ['#my-publications']);
  assert.deepEqual(navigations, []);
  assert.equal(page.data.postsState, 'ready');
  const topic = page.data.topics.find(item => item.topicId === notice.topicId);
  assert.equal(topic.state, 'needs_revision');
  assert.match(topic.reviewReason, /合成退回原因/);
  const old = await fetch(origin + `/api/v1/me/notifications/${notice.id}/read`,
    {method: 'POST', headers: {Authorization: `Bearer ${auth.token}`}});
  assert.deepEqual(await old.json(), {id: notice.id, read: true});
  console.log(JSON.stringify({scroll: scrolls[0], status: topic.state, reason: topic.reviewReason, legacyReceipt: 'unchanged'}));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
