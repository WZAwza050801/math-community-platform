/* L189 W8-10：在 Node 里用最小假件驱动真实 notification-push.js。
 * 运行：node tests/notification_push.test.mjs
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT = fs.readFileSync(path.join(HERE, '../site_app/static/notification-push.js'), 'utf8');

function makeStore() {
  const map = new Map();
  return {
    getItem(key) { return map.has(key) ? map.get(key) : null; },
    setItem(key, value) { map.set(key, String(value)); },
    removeItem(key) { map.delete(key); },
  };
}

function makeInput(field) {
  const listeners = {};
  return {
    tagName: 'INPUT',
    checked: false,
    attrs: {'data-push-toggle': field},
    getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; },
    addEventListener(name, handler) { listeners[name] = handler; },
    fire(name) { return listeners[name] ? listeners[name]() : undefined; },
  };
}

function makeRoot() {
  const inputs = [makeInput('title'), makeInput('badge'), makeInput('desktop')];
  const status = {textContent: ''};
  const count = {textContent: ''};
  return {
    inputs,
    status,
    count,
    querySelectorAll(selector) {
      return selector === '[data-push-toggle]' ? inputs : [];
    },
    querySelector(selector) {
      if (selector === '[data-push-status]') return status;
      if (selector === '[data-push-count]') return count;
      return null;
    },
  };
}

function boot({count = 0, status = 200, permission = 'granted', appBadge = true} = {}) {
  const root = makeRoot();
  const badge = {hidden: false};
  const store = makeStore();
  const notifications = [];
  const badges = [];
  const listeners = {};
  const timers = [];

  function Notification(title, options) {
    notifications.push({title, options});
  }
  Notification.permission = permission;
  Notification.requestPermission = async () => permission;

  const document = {
    title: '数学社区',
    hidden: false,
    listeners,
    querySelector(selector) {
      if (selector === '[data-unread-badge]') return badge;
      if (selector === '[data-push-settings]') return root;
      return null;
    },
    addEventListener(name, handler) { listeners[name] = handler; },
  };

  const navigator = appBadge ? {
    setAppBadge(value) { badges.push(value); },
    clearAppBadge() { badges.push(null); },
  } : {};

  let current = count;
  const window = {
    localStorage: store,
    listeners,
    navigator,
    Notification,
    fetch: async () => ({
      ok: status >= 200 && status < 300,
      status,
      json: async () => ({count: current, handle: 'hx'}),
    }),
    addEventListener(name, handler) { listeners['win:' + name] = handler; },
  };

  const sandbox = {
    document, window, navigator, Notification,
    localStorage: store,
    fetch: window.fetch,
    setInterval(fn) { timers.push(fn); return timers.length; },
    clearInterval() {},
    console,
  };
  vm.runInNewContext(SCRIPT, sandbox, {filename: 'notification-push.js'});
  return {
    root, store, notifications, badges, listeners, timers, document, window,
    setCount(value) { current = value; },
  };
}

const flush = () => new Promise(resolve => setTimeout(resolve, 0));

const tests = [
  ['defaults are all off and the title stays clean', async () => {
    const env = boot({count: 3});
    await flush();
    assert.equal(env.document.title, '数学社区');
    assert.deepEqual(env.notifications, []);
    assert.deepEqual(env.badges, []);
    for (const input of env.root.inputs) assert.equal(input.checked, false);
  }],
  ['title flashes the count only after the user opts in', async () => {
    const env = boot({count: 3});
    await flush();
    const title = env.root.inputs.find(i => i.attrs['data-push-toggle'] === 'title');
    title.checked = true;
    await title.fire('change');
    assert.equal(env.document.title, '(3) 数学社区');
    title.checked = false;
    await title.fire('change');
    assert.equal(env.document.title, '数学社区');
  }],
  ['badge is opt-in and cleared when switched off', async () => {
    const env = boot({count: 5});
    await flush();
    const badge = env.root.inputs.find(i => i.attrs['data-push-toggle'] === 'badge');
    badge.checked = true;
    await badge.fire('change');
    assert.equal(env.badges.at(-1), 5);
    badge.checked = false;
    await badge.fire('change');
    assert.equal(env.badges.at(-1), null);
  }],
  ['desktop notification never carries the topic title or body', async () => {
    const env = boot({count: 2});
    await flush();
    const desktop = env.root.inputs.find(i => i.attrs['data-push-toggle'] === 'desktop');
    desktop.checked = true;
    await desktop.fire('change');
    // 首次开启不改动标题，只发固定计数文案。
    const body = env.notifications.at(-1).options.body;
    assert.ok(body.includes('2 条未读通知'), body);
    for (const forbidden of ['紧性', '楼', '讨论', 'reply', 'topic']) {
      assert.ok(!body.includes(forbidden), forbidden + ' leaked into ' + body);
    }
  }],
  ['a rising count announces once with the fixed count-only body', async () => {
    const env = boot({count: 1});
    await flush();
    const desktop = env.root.inputs.find(i => i.attrs['data-push-toggle'] === 'desktop');
    desktop.checked = true;
    await desktop.fire('change');
    const optInBody = env.notifications.at(-1).options.body;
    assert.ok(optInBody.includes('1 条未读通知'), optInBody);
    env.setCount(2);
    env.timers[0]();          // 60 秒轮询回调
    await flush();
    const body = env.notifications.at(-1).options.body;
    assert.ok(body.includes('2 条未读通知'), body);
    for (const forbidden of ['紧性', '楼', '讨论', 'reply', 'topic']) {
      assert.ok(!body.includes(forbidden), forbidden + ' leaked into ' + body);
    }
    env.setCount(2);
    env.timers[0]();          // 计数不变时不再打扰
    await flush();
    assert.equal(env.notifications.length, 2);
  }],
  ['denied permission falls back to off and explains why', async () => {
    const env = boot({count: 1, permission: 'denied'});
    await flush();
    const desktop = env.root.inputs.find(i => i.attrs['data-push-toggle'] === 'desktop');
    desktop.checked = true;
    await desktop.fire('change');
    assert.equal(desktop.checked, false);
    assert.ok(env.root.status.textContent.includes('拒绝'), env.root.status.textContent);
    assert.deepEqual(env.notifications, []);
  }],
  ['preferences sync across tabs through storage', async () => {
    const env = boot({count: 4});
    await flush();
    env.store.setItem('community-push-prefs', JSON.stringify({title: true, badge: false, desktop: false}));
    env.listeners['win:storage']({key: 'community-push-prefs'});
    await flush();
    assert.equal(env.document.title, '(4) 数学社区');
    const title = env.root.inputs.find(i => i.attrs['data-push-toggle'] === 'title');
    assert.equal(title.checked, true);
  }],
  ['corrupt stored preferences fall back to all off', async () => {
    const env = boot({count: 1});
    env.store.setItem('community-push-prefs', '{not json');
    await flush();
    for (const input of env.root.inputs) assert.equal(input.checked, false);
    assert.equal(env.document.title, '数学社区');
  }],
  ['signed-out response stops polling without touching the title', async () => {
    const env = boot({count: 0, status: 401});
    await flush();
    assert.equal(env.document.title, '数学社区');
    assert.deepEqual(env.notifications, []);
  }],
];

let passed = 0;
for (const [name, run] of tests) {
  await run();
  passed += 1;
  console.log('ok - ' + name);
}
console.log(`notification push: ${passed} passed`);
