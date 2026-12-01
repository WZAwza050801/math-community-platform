const test = require('node:test');
const assert = require('node:assert/strict');

function setup({ platform = 'devtools', version = 'develop', savedPort = null, session = null } = {}) {
  const storage = new Map();
  if (savedPort !== null) storage.set('community.devPort', savedPort);
  if (session) storage.set('community.session', JSON.stringify(session));
  let appDefinition;
  let pageDefinition;
  let modal;
  let failPortWrite = false;
  let failSessionWrite = false;
  const requests = [];
  global.wx = {
    getSystemInfoSync: () => ({ platform }),
    getAccountInfoSync: () => ({ miniProgram: { envVersion: version } }),
    getStorageSync: (key) => storage.get(key),
    setStorageSync(key, value) {
      if (key === 'community.devPort' && failPortWrite) throw new Error('storage unavailable');
      if (key === 'community.session' && failSessionWrite) throw new Error('session storage unavailable');
      storage.set(key, value);
    },
    showModal(options) { modal = options; },
    request(options) { requests.push(options); options.success({ statusCode: 200, data: { status: 'live' } }); }
  };
  global.App = (value) => { appDefinition = value; };
  const appPath = require.resolve('../app');
  delete require.cache[appPath];
  require(appPath);
  const app = Object.assign({}, appDefinition, { globalData: { ...appDefinition.globalData } });
  global.getApp = () => app;
  app.onLaunch();
  global.Page = (value) => { pageDefinition = value; };
  const pagePath = require.resolve('../pages/me/index');
  delete require.cache[pagePath];
  require(pagePath);
  const page = Object.assign({}, pageDefinition, {
    data: { ...pageDefinition.data },
    setData(value) { Object.assign(this.data, value); }
  });
  return {
    app, page, storage, requests,
    get modal() { return modal; },
    failPortWrite(value) { failPortWrite = value; },
    failSessionWrite(value) { failSessionWrite = value; },
    environment(p, v) { platform = p; version = v; }
  };
}

function typePort(page, value) { page.editDemoPort({ detail: { value } }); }

test('development detection prefers the current device API and stays closed on errors', () => {
  const { isLocalDevtools } = require('../utils/dev_environment');
  let legacyCalls = 0;
  global.wx = {
    getDeviceInfo: () => ({ platform: 'devtools' }),
    getSystemInfoSync: () => { legacyCalls++; throw new Error('deprecated API called'); },
    getAccountInfoSync: () => ({ miniProgram: { envVersion: 'develop' } })
  };
  assert.equal(isLocalDevtools(), true);
  assert.equal(legacyCalls, 0);
  global.wx.getDeviceInfo = () => ({ platform: 'android' });
  assert.equal(isLocalDevtools(), false);
  global.wx.getDeviceInfo = () => { throw new Error('unavailable'); };
  assert.equal(isLocalDevtools(), false);
  assert.equal(legacyCalls, 0);
  global.wx.getDeviceInfo = () => ({ platform: 'devtools' });
  global.wx.getAccountInfoSync = () => ({ miniProgram: { envVersion: 'release' } });
  assert.equal(isLocalDevtools(), false);
});

test('older base libraries use the legacy platform API when the current API is absent', () => {
  const { isLocalDevtools } = require('../utils/dev_environment');
  global.wx = {
    getSystemInfoSync: () => ({ platform: 'devtools' }),
    getAccountInfoSync: () => ({ miniProgram: { envVersion: 'develop' } })
  };
  assert.equal(isLocalDevtools(), true);
  delete global.wx.getSystemInfoSync;
  assert.equal(isLocalDevtools(), false);
});

test('saved local port applies only inside developer tools development mode', () => {
  assert.equal(setup({ savedPort: '8997' }).app.globalData.apiBase, 'http://127.0.0.1:8997');
  for (const values of [
    { platform: 'android', version: 'develop', savedPort: '8997' },
    { platform: 'devtools', version: 'trial', savedPort: '8997' },
    { platform: 'devtools', version: 'release', savedPort: '8997' },
    { platform: 'devtools', version: 'develop', savedPort: 'https://evil.example' },
    { platform: 'devtools', version: 'develop', savedPort: '65536' }
  ]) assert.equal(setup(values).app.globalData.apiBase, 'http://127.0.0.1:8000');
});

test('confirmed port change isolates the old session and keeps its drafts', async () => {
  const session = { token: 'old-token', server: 'http://127.0.0.1:8000', generation: 1,
    user: { forumUserId: 'a', handle: 'alice' }, drafts: { proof: { title: '旧服务草稿' } } };
  const x = setup({ session });
  x.page.onShow();
  typePort(x.page, '8997');
  x.page.changeDemoPort();
  assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8000');
  assert.ok(x.modal);
  x.modal.success({ confirm: true });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8997');
  const next = JSON.parse(x.storage.get('community.session'));
  assert.equal(next.token, null);
  assert.equal(next.suspendedDrafts[0].server, 'http://127.0.0.1:8000');
  assert.equal(next.suspendedDrafts[0].drafts.proof.title, '旧服务草稿');
  x.requests.length = 0;
  await require('../utils/net').request('/health/live');
  assert.match(x.requests[0].url, /^http:\/\/127\.0\.0\.1:8997\//);
  assert.equal(x.requests[0].header.Authorization, undefined);
});

test('invalid values and storage failures never switch the service', () => {
  const x = setup();
  x.page.onShow();
  typePort(x.page, 'https://evil.example');
  x.page.changeDemoPort();
  assert.equal(x.modal, undefined);
  assert.match(x.page.data.devStatus, /端口/);
  typePort(x.page, '8997');
  x.page.changeDemoPort();
  x.failPortWrite(true);
  x.modal.success({ confirm: true });
  assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8000');
  assert.match(x.page.data.devStatus, /保存|存储/);
});

test('port controls stay hidden and inactive outside the developer-tools development environment', () => {
  for (const values of [{ platform: 'android' }, { version: 'trial' }, { version: 'release' }]) {
    const x = setup(values);
    x.page.onShow();
    assert.equal(x.page.data.devToolsVisible, false);
    typePort(x.page, '8997');
    x.page.changeDemoPort();
    assert.equal(x.modal, undefined);
    assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8000');
  }
});

test('a failed session write still never sends the old token to the new server', async () => {
  const session = { token: 'old-token', server: 'http://127.0.0.1:8000', generation: 1,
    user: { forumUserId: 'a', handle: 'alice' }, drafts: { proof: { title: '旧稿' } } };
  const x = setup({ session });
  x.page.onShow();
  typePort(x.page, '8997');
  x.page.changeDemoPort();
  x.failSessionWrite(true);
  x.modal.success({ confirm: true });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8997');
  assert.equal(x.page.data.signedIn, false);
  assert.equal(JSON.parse(x.storage.get('community.session')).token, 'old-token');
  x.requests.length = 0;
  await require('../utils/net').request('/health/live');
  assert.equal(x.requests[0].header.Authorization, undefined);
});

test('cancelling the switch leaves the selected service and stored port unchanged', () => {
  const x = setup();
  x.page.onShow();
  typePort(x.page, '8997');
  x.page.changeDemoPort();
  x.modal.success({ confirm: false });
  assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8000');
  assert.equal(x.storage.has('community.devPort'), false);
});

test('stale confirmations cannot switch after the page hides, input changes or mode changes', () => {
  for (const change of ['hide', 'input', 'mode']) {
    const x = setup();
    x.page.onShow();
    typePort(x.page, '8997');
    x.page.changeDemoPort();
    const reply = x.modal.success;
    if (change === 'hide') x.page.onHide();
    if (change === 'input') typePort(x.page, '8998');
    if (change === 'mode') x.environment('devtools', 'release');
    reply({ confirm: true });
    assert.equal(x.app.globalData.apiBase, 'http://127.0.0.1:8000');
  }
});
