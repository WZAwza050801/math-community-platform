/* L189 W8-09：只负责注册离线缓存；缓存规则全部在 /sw.js 里。 */
'use strict';

(function () {
  if (!('serviceWorker' in navigator)) return;

  var bar = null;

  function ensureBar() {
    if (bar || !document.body) return bar;
    bar = document.createElement('p');
    bar.setAttribute('role', 'status');
    bar.setAttribute('aria-live', 'polite');
    bar.setAttribute('data-offline-notice', '');
    bar.className = 'offline-notice';
    bar.textContent = '离线：可以阅读已缓存的公开页面；发表、回复、赞同与站务操作不会提交。';
    document.body.appendChild(bar);
    return bar;
  }

  function syncOnlineState() {
    var offline = navigator.onLine === false;
    if (offline) {
      ensureBar();
      document.documentElement.setAttribute('data-offline', '1');
    } else {
      document.documentElement.removeAttribute('data-offline');
      if (bar) {
        bar.parentNode.removeChild(bar);
        bar = null;
      }
      revalidateCachedPages();
    }
  }

  /* 联网时让 Service Worker 重新核对已缓存的公开页：撤下与换号后立即失效。 */
  function revalidateCachedPages() {
    if (!('serviceWorker' in navigator) || navigator.onLine === false) return;
    navigator.serviceWorker.ready.then(function (registration) {
      var worker = registration.active;
      if (worker) worker.postMessage({ type: 'revalidate-public-cache' });
    }).catch(function () {});
  }

  window.addEventListener('online', syncOnlineState);
  window.addEventListener('offline', syncOnlineState);
  document.addEventListener('DOMContentLoaded', syncOnlineState);
  syncOnlineState();

  navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {
    /* 注册失败（例如非安全上下文）时退回纯在线模式，不提示错误。 */
  });
})();
