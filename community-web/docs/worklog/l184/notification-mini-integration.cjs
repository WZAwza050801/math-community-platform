const assert = require('node:assert/strict');
const path = require('node:path');

const origin = 'http://127.0.0.1:18927';
const root = path.resolve(__dirname, '../../../../community-mobile/miniprogram');
const draft = { topicId: 101, postNumber: 1, expectedVersion: 1, sourceMarkdown: '原有草稿', reason: '理由',
  intentId: 'notification-mini-draft', submissionPending: false };

async function main() {
  const login = await fetch(origin + '/api/v1/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email: 'lin.an@campus.example', password: 'fixture-password'})});
  assert.equal(login.status, 200);
  const auth = await login.json();
  let session = {token: auth.token, user: auth.user, server: origin, generation: 1, drafts: {correction: draft}};
  const list = await fetch(origin + '/api/v1/me/notifications', {headers: {Authorization: `Bearer ${auth.token}`}});
  const notices = (await list.json()).items;
  const notice = notices.find(item => item.id === 'legacy-correction');
  assert.ok(notice);
  assert.deepEqual(Object.keys(notice).sort(), ['body', 'id', 'postNumber', 'read', 'topicId']);
  assert.equal(notice.read, false);
  let definition;
  const navigation = [];
  global.Page = value => { definition = value; };
  global.getApp = () => ({globalData: {apiBase: origin}});
  global.wx = {
    getStorageSync: () => JSON.stringify(session),
    setStorageSync: (_key, value) => { session = JSON.parse(value); },
    navigateTo: ({url}) => navigation.push(url),
    request(options) {
      fetch(options.url, {method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined})
        .then(async response => options.success({statusCode: response.status, data: await response.json()}))
        .catch(error => options.fail({errMsg: error.message}));
    },
  };
  require(path.join(root, 'pages/me/index.js'));
  const me = Object.assign({}, definition, {data: {...definition.data, signedIn: true, notificationsState: 'ready', notifications: [notice]},
    displayOwner: `${origin}\u0000${auth.user.forumUserId}`, setData(value) { Object.assign(this.data, value); }});
  await me.openNotice({currentTarget: {dataset: {id: notice.id}}});
  assert.deepEqual(navigation, ['/pages/correction/index?history=1']);
  assert.equal(me.data.notifications[0].read, true);
  require(path.join(root, 'pages/correction/index.js'));
  const correction = Object.assign({}, definition, {data: {...definition.data},
    setData(value, callback) { Object.assign(this.data, value); if (callback) callback(); }});
  await correction.onLoad({history: '1'});
  const deadline = Date.now() + 5000;
  while (correction.data.historyState === 'loading' && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(correction.data.historyState, 'ready');
  assert.ok(correction.data.history.some(item => item.reviewReason.includes('合成审核说明')));
  assert.equal(correction.data.sourceMarkdown, draft.sourceMarkdown);
  assert.equal(session.drafts.correction.sourceMarkdown, draft.sourceMarkdown);
  const oldReceipt = await fetch(origin + '/api/v1/me/notifications/legacy-correction/read',
    {method: 'POST', headers: {Authorization: `Bearer ${auth.token}`}});
  assert.deepEqual(await oldReceipt.json(), {id: 'legacy-correction', read: true});
  const otherLogin = await fetch(origin + '/api/v1/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email: 'qiao.bei@outside.example', password: 'fixture-password'})});
  const other = await otherLogin.json();
  const denied = await fetch(origin + '/api/v1/me/notifications/legacy-correction/read?includeTargetType=true',
    {method: 'POST', headers: {Authorization: `Bearer ${other.token}`}});
  assert.equal(denied.status, 404);
  console.log(JSON.stringify({navigation: navigation[0], history: correction.data.historyState,
    reviewFound: true, draftPreserved: true, oldReceipt: 'unchanged', otherAccount: denied.status}));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
