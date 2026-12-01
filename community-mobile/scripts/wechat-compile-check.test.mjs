import test from 'node:test';
import assert from 'node:assert/strict';
import { assertSafeState, findProjectTargets, waitForReplacement, waitForNews, logStatus, parseCompileArgs } from './wechat-compile-check.mjs';

test('compile checks only explicitly supported local demo ports', () => {
  assert.equal(parseCompileArgs(['--compile']), 8998);
  assert.equal(parseCompileArgs(['--compile', '--demo-port', '8999']), 8999);
  assert.equal(parseCompileArgs(['--compile', '--demo-port', '8996']), 8996);
  assert.equal(parseCompileArgs(['--compile', '--demo-port', '8995']), 8995);
  for (const args of [[], ['--demo-port', '8999'], ['--compile', '--demo-port', '8000'],
    ['--compile', '--demo-port', '8999x'], ['--compile', '--demo-port', '8999', 'extra']]) {
    assert.throws(() => parseCompileArgs(args));
  }
  const safe = { routes: ['pages/news/index'], keys: ['community.devPort'], origin: 'http://127.0.0.1:8999', appId: 'touristappid', envVersion: 'develop' };
  assert.doesNotThrow(() => assertSafeState(safe, 8999));
  assert.doesNotThrow(() => assertSafeState({ ...safe, origin: 'http://127.0.0.1:8996' }, 8996));
  assert.doesNotThrow(() => assertSafeState({ ...safe, origin: 'http://127.0.0.1:8995' }, 8995));
  assert.throws(() => assertSafeState(safe, 8995));
  assert.throws(() => assertSafeState(safe, 8996));
  assert.throws(() => assertSafeState(safe, 8998));
  assert.throws(() => assertSafeState({ ...safe, origin: 'http://127.0.0.1:8000' }, 8000));
});

test('compilation refuses existing sessions, drafts, other pages and other services', () => {
  const safe = { routes: ['pages/news/index'], keys: ['community.devPort'], origin: 'http://127.0.0.1:8998', appId: 'touristappid', envVersion: 'develop' };
  assert.doesNotThrow(() => assertSafeState(safe));
  for (const change of [
    { keys: ['community.devPort', 'community.session'] },
    { keys: ['community.devPort', 'community.draft'] },
    { routes: ['pages/news/index', 'pages/composer/index'] },
    { routes: ['pages/me/index'] },
    { origin: 'http://127.0.0.1:8000' },
    { appId: 'wx-real' },
    { envVersion: 'release' },
    { keys: null },
  ]) assert.throws(() => assertSafeState({ ...safe, ...change }));
});

test('only the requested project and its own app service are selected', () => {
  const target = '/test/math/miniprogram';
  const items = [
    { id: 'other', type: 'page', url: 'chrome-extension://x/index.html?projectpath=%2Fother' },
    { id: 'ide', type: 'page', url: 'chrome-extension://x/index.html?projectpath=%2Ftest%2Fmath%2Fminiprogram' },
    { id: 'wrong-service', parentId: 'other', url: 'http://127.0.0.1/appservice/mainframe' },
    { id: 'our-service', parentId: 'ide', url: 'http://127.0.0.1/appservice/mainframe' },
  ];
  const found = findProjectTargets(items, target);
  assert.equal(found.ide.id, 'ide');
  assert.equal(found.service.id, 'our-service');
  assert.throws(() => findProjectTargets(items, '/test/wrong'));
  assert.throws(() => findProjectTargets([...items, items[1]], target));
  assert.throws(() => findProjectTargets([...items, { ...items[3], id: 'duplicate-service' }], target));
});

test('the old running service is not accepted as evidence of compilation', async () => {
  let tick = 0;
  const clock = () => tick;
  const sleep = async () => { tick += 1; };
  await assert.rejects(waitForReplacement(async () => ({ id: 'old' }), 'old', { clock, sleep, timeout: 3 }), /未观察到/);
  tick = 0;
  const values = [null, { id: 'old' }, { id: 'new' }];
  const next = await waitForReplacement(async () => values.shift(), 'old', { clock, sleep, timeout: 5 });
  assert.equal(next.id, 'new');
});

test('startup reads may fail transiently but incomplete or wrong data never passes', async () => {
  let tick = 0;
  const options = { clock: () => tick, sleep: async () => { tick += 1; }, timeout: 5 };
  const reads = [new Error('initializing'), { route: 'pages/news/index', news: 0, origin: 'http://127.0.0.1:8998' },
    { route: 'pages/news/index', news: 2, origin: 'http://127.0.0.1:8998' }];
  const result = await waitForNews(async () => { const next = reads.shift(); if (next instanceof Error) throw next; return next; }, options);
  assert.equal(result.news, 2);
  tick = 0;
  await assert.rejects(waitForNews(async () => ({ route: 'pages/news/index', news: 2, origin: 'http://127.0.0.1:8000' }), options), /未读取/);
  tick = 0;
  const other = await waitForNews(async () => ({ route: 'pages/news/index', news: 2, origin: 'http://127.0.0.1:8999' }), { ...options, demoPort: 8999 });
  assert.equal(other.origin, 'http://127.0.0.1:8999');
  tick = 0;
  await assert.rejects(waitForNews(async () => ({ route: 'pages/news/index', news: 2, origin: 'http://127.0.0.1:8998' }), { ...options, demoPort: 8999 }), /未读取/);
});

test('observed errors remain visible and result in a nonzero status', () => {
  assert.deepEqual(logStatus([{ level: 'warning' }]), { errorCount: 0, exitCode: 0 });
  assert.deepEqual(logStatus([{ level: 'warning' }, { level: 'error', source: 'SdkReport' }]), { errorCount: 1, exitCode: 2 });
});
