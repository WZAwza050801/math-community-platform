/* L189 W8-09：在 Node 里用假 CacheStorage / fetch 驱动真实 sw.js，验证缓存边界。
 * 运行：node tests/pwa_service_worker.test.mjs
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const SW_PATH = new URL('../site_app/static/sw.js', import.meta.url);
const ORIGIN = 'http://example.test';

class FakeCache {
  constructor() { this.store = new Map(); }
  async match(request) {
    const key = typeof request === 'string' ? request : request.url;
    const found = this.store.get(key);
    return found ? found.clone() : undefined;
  }
  async put(request, response) {
    const key = typeof request === 'string' ? request : request.url;
    this.store.set(key, response);
  }
  async delete(request) {
    const key = typeof request === 'string' ? request : request.url;
    return this.store.delete(key);
  }
  async keys() {
    return [...this.store.keys()].map((url) => new Request(url));
  }
  async addAll(urls) {
    for (const url of urls) {
      this.store.set(new URL(url, ORIGIN).href, new Response('precached', {
        status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' },
      }));
    }
  }
}

class FakeCaches {
  constructor() { this.named = new Map(); }
  async open(name) {
    if (!this.named.has(name)) this.named.set(name, new FakeCache());
    return this.named.get(name);
  }
  async keys() { return [...this.named.keys()]; }
  async delete(name) { return this.named.delete(name); }
}

function makeRequest(path, options = {}) {
  return {
    url: ORIGIN + path,
    method: options.method || 'GET',
    mode: options.mode || 'same-origin',
    headers: new Headers(options.headers || {}),
  };
}

function loadWorkerWithFetch() {
  const handlers = {};
  const caches = new FakeCaches();
  const state = { fetchImpl: async () => { throw new Error('fetch not configured'); } };
  const sandbox = {
    URL,
    Request,
    Response,
    Headers,
    JSON,
    Promise,
    console,
    caches,
    fetch: async (...args) => {
      const response = await state.fetchImpl(...args);
      // 真实网络 Response 自带最终 URL；假 Response 在这里补齐，便于重定向判断。
      if (response && !response.url) {
        const target = args[0];
        Object.defineProperty(response, 'url', {
          value: typeof target === 'string' ? new URL(target, ORIGIN).href : target.url,
        });
      }
      return response;
    },
    self: {
      location: { origin: ORIGIN },
      addEventListener(type, handler) { handlers[type] = handler; },
      skipWaiting() {},
      clients: { claim() {} },
    },
  };
  vm.runInNewContext(fs.readFileSync(SW_PATH, 'utf8'), sandbox, { filename: 'sw.js' });
  assert.equal(typeof handlers.fetch, 'function', 'sw.js 必须注册 fetch 处理器');
  return {
    caches,
    handlers,
    setFetch(impl) { state.fetchImpl = impl; },
    async dispatch(request) {
      let captured;
      await handlers.fetch({ request, respondWith(promise) { captured = promise; } });
      return captured ? await captured : undefined;
    },
  };
}

function html(body, headers = {}) {
  return new Response(body, {
    status: 200,
    headers: { 'Content-Type': 'text/html; charset=utf-8', ...headers },
  });
}

async function publicNav(worker) {
  const request = makeRequest('/discussions/102', { mode: 'navigate' });
  worker.setFetch(async () => html('<html><body>公开讨论</body></html>'));
  const response = await worker.dispatch(request);
  assert.equal(response.status, 200);
  const cache = await worker.caches.open('math-community-public-v1');
  assert.ok(await cache.match(request), '匿名公开页应写入缓存');
}

async function testPublicPageIsCached() {
  const worker = loadWorkerWithFetch();
  await publicNav(worker);
}

async function testAuthenticatedHtmlIsNeverCachedAndPurges() {
  const worker = loadWorkerWithFetch();
  await publicNav(worker);
  const request = makeRequest('/discussions/102', { mode: 'navigate' });
  worker.setFetch(async () => html('<html><body><a data-private-identity>我</a></body></html>'));
  const response = await worker.dispatch(request);
  assert.equal(response.status, 200);
  const cache = await worker.caches.open('math-community-public-v1');
  assert.equal(await cache.match(request), undefined, '带登录身份的 HTML 不得进入缓存');
  assert.equal(await cache.match(ORIGIN + '/'), undefined, '换号/登录后应清空公开缓存');
}

async function testPrivateCacheControlIsSkippedWithoutPurging() {
  const worker = loadWorkerWithFetch();
  await publicNav(worker);
  const request = makeRequest('/discussions/9', { mode: 'navigate' });
  worker.setFetch(async () => html('<html><body>每人不同</body></html>', { 'Cache-Control': 'private, no-store' }));
  await worker.dispatch(request);
  const cache = await worker.caches.open('math-community-public-v1');
  assert.equal(await cache.match(request), undefined, 'private/no-store 页面不得进入缓存');
  assert.ok(await cache.match(makeRequest('/discussions/102')), '其他公开页不应被连带清空');
}

async function testNonPublicPathsAreNotCached() {
  const worker = loadWorkerWithFetch();
  for (const path of ['/account', '/staff/discussions/102', '/search?q=x', '/login']) {
    const request = makeRequest(path, { mode: 'navigate' });
    worker.setFetch(async () => html('<html><body>非公开</body></html>'));
    await worker.dispatch(request);
  }
  const cache = await worker.caches.open('math-community-public-v1');
  for (const path of ['/account', '/staff/discussions/102', '/login']) {
    assert.equal(await cache.match(ORIGIN + path), undefined, path + ' 不得进入缓存');
  }
}

async function testWithdrawnPageInvalidatesCache() {
  const worker = loadWorkerWithFetch();
  const request = makeRequest('/discussions/102', { mode: 'navigate' });
  worker.setFetch(async () => html('<html><body>公开讨论</body></html>'));
  await worker.dispatch(request);
  const cache = await worker.caches.open('math-community-public-v1');
  assert.ok(await cache.match(request));
  worker.setFetch(async () => new Response('已撤下', { status: 404, headers: { 'Content-Type': 'text/html' } }));
  const response = await worker.dispatch(request);
  assert.equal(response.status, 404);
  assert.equal(await cache.match(request), undefined, '撤下后的 404 必须让旧缓存立即失效');
}

async function testOfflineNavigationFallsBackToCacheThenShell() {
  const worker = loadWorkerWithFetch();
  await publicNav(worker);
  const cachedRequest = makeRequest('/discussions/102', { mode: 'navigate' });
  worker.setFetch(async () => { throw new Error('offline'); });
  const cached = await worker.dispatch(cachedRequest);
  assert.equal(cached.status, 200);
  assert.match(await cached.text(), /公开讨论/);

  const shell = await worker.caches.open('math-community-shell-v1');
  const offlinePage = new Response('<html>离线页</html>', { status: 200, headers: { 'Content-Type': 'text/html' } });
  await shell.put('/static/offline.html', offlinePage);
  const uncachedRequest = makeRequest('/news/some-new-story', { mode: 'navigate' });
  const fallback = await worker.dispatch(uncachedRequest);
  assert.match(await fallback.text(), /离线页/, '未缓存的页面离线时应回退到离线说明页');
}

async function testOfflineWriteIsExplicitlyRejected() {
  const worker = loadWorkerWithFetch();
  worker.setFetch(async () => { throw new Error('offline'); });
  const nav = makeRequest('/discussions/102/reply', { method: 'POST', mode: 'navigate' });
  const navResponse = await worker.dispatch(nav);
  assert.equal(navResponse.status, 503);
  assert.equal(navResponse.headers.get('X-Offline-Blocked'), '1');
  assert.match(await navResponse.text(), /离线状态下不能发表/);
  assert.equal(navResponse.headers.get('Cache-Control'), 'no-store');

  const api = makeRequest('/api/v1/discussions/102/posts', {
    method: 'POST', headers: { Accept: 'application/json' },
  });
  const apiResponse = await worker.dispatch(api);
  assert.equal(apiResponse.status, 503);
  const payload = JSON.parse(await apiResponse.text());
  assert.equal(payload.error, 'offline_write_blocked');
}

async function testOnlineWritePassesThrough() {
  const worker = loadWorkerWithFetch();
  worker.setFetch(async () => new Response(JSON.stringify({ ok: true }), {
    status: 200, headers: { 'Content-Type': 'application/json' },
  }));
  const request = makeRequest('/api/v1/discussions/102/posts', { method: 'POST' });
  const response = await worker.dispatch(request);
  assert.equal(response.status, 200);
  assert.equal((await response.json()).ok, true);
}

async function testApiGetAndCrossOriginAreNotIntercepted() {
  const worker = loadWorkerWithFetch();
  const api = makeRequest('/api/v1/discussions/102');
  assert.equal(await worker.dispatch(api), undefined, 'API GET 不应被 Service Worker 接管');
  const external = {
    url: 'https://www.bilibili.com/video/BV1xx',
    method: 'GET',
    mode: 'no-cors',
    headers: new Headers(),
  };
  assert.equal(await worker.dispatch(external), undefined, '外站资源不应被 Service Worker 接管');
}

async function testStaticAssetsAreCached() {
  const worker = loadWorkerWithFetch();
  const request = makeRequest('/static/site.css');
  worker.setFetch(async () => new Response('body{}', { status: 200, headers: { 'Content-Type': 'text/css' } }));
  const response = await worker.dispatch(request);
  assert.equal(response.status, 200);
  const cache = await worker.caches.open('math-community-public-v1');
  assert.ok(await cache.match(request), '静态资源应缓存');
  worker.setFetch(async () => { throw new Error('offline'); });
  const offline = await worker.dispatch(request);
  assert.equal(offline.status, 200);
  assert.equal(await offline.text(), 'body{}');
}

async function testRevalidateDropsWithdrawnAndPrivatePages() {
  const worker = loadWorkerWithFetch();
  await publicNav(worker);
  const newsRequest = makeRequest('/news/story-a', { mode: 'navigate' });
  worker.setFetch(async () => html('<html><body>新闻 A</body></html>'));
  await worker.dispatch(newsRequest);
  const cache = await worker.caches.open('math-community-public-v1');
  assert.ok(await cache.match(newsRequest));

  // 新闻 A 撤下（404），讨论 102 变成登录后的私有视图；首页仍是公开页。
  worker.setFetch(async (request) => {
    const path = new URL(typeof request === 'string' ? request : request.url).pathname;
    if (path === '/news/story-a') return new Response('撤下', { status: 404 });
    if (path === '/discussions/102') return html('<html><body><a data-private-identity>我</a></body></html>');
    return html('<html><body>首页</body></html>');
  });
  let pending;
  await worker.handlers.message({
    data: { type: 'revalidate-public-cache' },
    waitUntil(promise) { pending = promise; },
  });
  await pending;
  assert.equal(await cache.match(newsRequest), undefined, '撤下的页面必须在重新核对后移出缓存');
  assert.equal(await cache.match(makeRequest('/discussions/102')), undefined, '转为登录视图的页面必须移出缓存');
}

async function testPurgeMessageClearsPublicCache() {
  const worker = loadWorkerWithFetch();
  await publicNav(worker);
  let pending;
  await worker.handlers.message({ data: { type: 'purge-public-caches' }, waitUntil(promise) { pending = promise; } });
  await pending;
  const cache = await worker.caches.open('math-community-public-v1');
  assert.equal(await cache.match(makeRequest('/discussions/102')), undefined);
}

const tests = [
  testPublicPageIsCached,
  testAuthenticatedHtmlIsNeverCachedAndPurges,
  testPrivateCacheControlIsSkippedWithoutPurging,
  testNonPublicPathsAreNotCached,
  testWithdrawnPageInvalidatesCache,
  testOfflineNavigationFallsBackToCacheThenShell,
  testOfflineWriteIsExplicitlyRejected,
  testOnlineWritePassesThrough,
  testApiGetAndCrossOriginAreNotIntercepted,
  testStaticAssetsAreCached,
  testRevalidateDropsWithdrawnAndPrivatePages,
  testPurgeMessageClearsPublicCache,
];

let passed = 0;
for (const test of tests) {
  await test();
  passed += 1;
  console.log('ok - ' + test.name);
}
console.log(`pwa service worker: ${passed} passed`);
