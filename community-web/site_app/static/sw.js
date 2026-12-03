/* L189 W8-09：PWA 离线缓存。
 * 原则：
 * 1. 只缓存匿名可读的公开页面与 /static/ 静态资源；
 * 2. 带登录身份的 HTML（含 data-private-identity）绝不入缓存，并立即清空公开缓存，换号不串页；
 * 3. HTML 走网络优先：撤下、改名、移动到新专题后，联网打开立即看到服务端的最新状态；
 * 4. 非 GET 请求离线时明确拒绝，不发往缓存，也不伪造成功。
 */
'use strict';

const SHELL_CACHE = 'math-community-shell-v1';
const PUBLIC_CACHE = 'math-community-public-v1';
const PRECACHE = ['/static/offline.html', '/static/app-icon.svg'];

/* 只缓存这些公开读路径的匿名 HTML；账户、站务、登录、搜索等一律不缓存。 */
const PUBLIC_PAGE_PATTERNS = [
  /^\/$/,
  /^\/communities\/?$/,
  /^\/communities\/[^/]+\/?$/,
  /^\/discussions\/?$/,
  /^\/discussions\/\d+\/?$/,
  /^\/news\/?$/,
  /^\/news\/[^/]+\/?$/,
  /^\/problems\/?$/,
  /^\/problems\/[^/]+\/?$/,
  /^\/help\/?$/,
];

function isPublicPage(url) {
  return PUBLIC_PAGE_PATTERNS.some(function (pattern) { return pattern.test(url.pathname); });
}

function isStaticAsset(url) {
  return url.pathname.indexOf('/static/') === 0;
}

function isPrivateResponse(response) {
  const cacheControl = (response.headers.get('Cache-Control') || '').toLowerCase();
  if (cacheControl.indexOf('no-store') !== -1 || cacheControl.indexOf('private') !== -1) return true;
  return false;
}

function isAuthenticatedHtml(text) {
  /* base.html 只在站内已登录时渲染 data-private-identity。 */
  return text.indexOf('data-private-identity') !== -1;
}

async function purgePublicCache() {
  try {
    await caches.delete(PUBLIC_CACHE);
  } catch (error) {
    /* 缓存不可用时不影响网络请求本身。 */
  }
}

function offlineWriteHtml() {
  return '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
    + '<meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<title>离线状态下不能发表 · 数学社区</title>'
    + '<style>body{margin:0;padding:2rem 1.2rem;font-family:system-ui,sans-serif;background:#f7f4ec;color:#232323;line-height:1.7}'
    + 'main{max-width:34rem;margin:0 auto}h1{font-size:1.3rem}p{color:#4a4a4a}a{color:#145e5a}</style></head>'
    + '<body><main><h1>离线状态下不能发表</h1>'
    + '<p>当前没有网络连接，回复、发表、赞同、举报、登录与站务操作都不会提交，也不会进入任何队列。</p>'
    + '<p>请恢复网络后再试；已经写好但未提交的内容仍留在当前页面里。</p>'
    + '<p><a href="/">返回首页</a></p></main></body></html>';
}

function offlineWriteResponse(request) {
  const wantsHtml = request.mode === 'navigate'
    || (request.headers.get('accept') || '').indexOf('text/html') !== -1;
  if (wantsHtml) {
    return new Response(offlineWriteHtml(), {
      status: 503,
      headers: {
        'Content-Type': 'text/html; charset=utf-8',
        'Cache-Control': 'no-store',
        'X-Offline-Blocked': '1',
      },
    });
  }
  return new Response(JSON.stringify({
    error: 'offline_write_blocked',
    message: '离线状态下不能发表、回复或修改内容。',
  }), {
    status: 503,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Offline-Blocked': '1',
    },
  });
}

async function handleWrite(request) {
  try {
    return await fetch(request);
  } catch (error) {
    return offlineWriteResponse(request);
  }
}

async function offlineFallback() {
  const shell = await caches.open(SHELL_CACHE);
  const page = await shell.match('/static/offline.html');
  if (page) return page;
  return new Response('离线，且没有可用的缓存页面。', {
    status: 503,
    headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' },
  });
}

async function handleNavigation(request) {
  const url = new URL(request.url);
  let response;
  try {
    response = await fetch(request);
  } catch (error) {
    const publicCache = await caches.open(PUBLIC_CACHE);
    const cached = isPublicPage(url) ? await publicCache.match(request) : undefined;
    return cached || offlineFallback();
  }

  if (!isPublicPage(url)) return response;
  /* 跳转到别的页面（例如登录页）时不按被请求的公开地址缓存。 */
  if (new URL(response.url).pathname !== url.pathname) return response;
  const contentType = response.headers.get('Content-Type') || '';
  if (contentType.indexOf('text/html') === -1) return response;

  const publicCache = await caches.open(PUBLIC_CACHE);
  if (!response.ok) {
    /* 撤下或删除后的 404/410 立即让旧缓存失效。 */
    if (response.status === 404 || response.status === 410) await publicCache.delete(request);
    return response;
  }

  const text = await response.clone().text();
  if (isAuthenticatedHtml(text)) {
    /* 登录或换号后，之前匿名缓存的内容立即清空，避免身份串页。 */
    await purgePublicCache();
    return response;
  }
  if (isPrivateResponse(response)) {
    /* 服务端自己声明 no-store/private 的页面（含每人不同的关注、收藏状态）不缓存，
     * 但也不因此清空其他公开页。 */
    await publicCache.delete(request);
    return response;
  }
  try {
    await publicCache.put(request, response.clone());
  } catch (error) {
    /* 配额不足或缓存被禁用时静默降级为纯网络。 */
  }
  return response;
}

/* 联网回到公开页时重新核对已缓存的公开读页面：撤下、转为私有或换号后的条目立即删除。 */
async function revalidatePublicCache() {
  const cache = await caches.open(PUBLIC_CACHE);
  const keys = await cache.keys();
  await Promise.all(keys.map(async function (key) {
    const url = new URL(key.url);
    if (!isPublicPage(url) && !isStaticAsset(url)) {
      await cache.delete(key);
      return;
    }
    if (isStaticAsset(url)) return;
    try {
      const request = new Request(key.url, { credentials: 'same-origin', redirect: 'follow' });
      const response = await fetch(request, { cache: 'no-store' });
      if (!response.ok) {
        if (response.status === 404 || response.status === 410) await cache.delete(key);
        return;
      }
      const text = await response.clone().text();
      if (isAuthenticatedHtml(text) || isPrivateResponse(response)) {
        await cache.delete(key);
        return;
      }
      await cache.put(key, response);
    } catch (error) {
      /* 仍然离线时保留现有缓存，等下次联网再核对。 */
    }
  }));
}

async function handleStatic(request) {
  const cache = await caches.open(PUBLIC_CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) {
    try {
      await cache.put(request, response.clone());
    } catch (error) {
      /* 忽略配额错误。 */
    }
  }
  return response;
}

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(SHELL_CACHE)
      .then(function (cache) { return cache.addAll(PRECACHE); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (key) {
        if (key !== SHELL_CACHE && key !== PUBLIC_CACHE) return caches.delete(key);
        return undefined;
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('message', function (event) {
  const data = event.data || {};
  if (data.type === 'purge-public-caches') {
    event.waitUntil(purgePublicCache());
  } else if (data.type === 'revalidate-public-cache') {
    event.waitUntil(revalidatePublicCache());
  }
});

self.addEventListener('fetch', function (event) {
  const request = event.request;
  const url = new URL(request.url);
  /* 外站资源交给页面自己的“同意加载”逻辑，SW 不碰。 */
  if (url.origin !== self.location.origin) return;
  if (url.pathname === '/sw.js') return;

  if (request.method !== 'GET') {
    event.respondWith(handleWrite(request));
    return;
  }
  /* API 不进缓存；离线时让请求自然失败，不做伪造。 */
  if (url.pathname.indexOf('/api/') === 0) return;

  if (isStaticAsset(url)) {
    event.respondWith(handleStatic(request));
    return;
  }
  if (request.mode === 'navigate') {
    event.respondWith(handleNavigation(request));
  }
});
