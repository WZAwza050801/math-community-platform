(() => {
  const link = document.querySelector('[data-list-more]');
  const status = document.querySelector('[data-list-status]');
  if (!link || !status) return;
  let pending = null;
  let revision = 0;
  let loadedPages = 0;
  const historyKey = 'communityListPosition';
  const listUrl = location.pathname + location.search;
  const saved = history.state && history.state[historyKey];
  const navigation = performance.getEntriesByType('navigation')[0];
  link.textContent = '加载更多';

  function savePosition() {
    try {
      const state = history.state && typeof history.state === 'object' ? history.state : {};
      history.replaceState({...state, [historyKey]: {url: listUrl, pages: loadedPages, y: window.scrollY}}, '');
    } catch (_) { /* History storage may be unavailable; the list remains usable. */ }
  }
  window.addEventListener('pagehide', () => {
    savePosition();
    const list = document.querySelector('[data-list-content]');
    if (list) list.hidden = true;
  });
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    try {
      const state = history.state && typeof history.state === 'object' ? history.state : {};
      const position = state[historyKey];
      if (position && position.url === listUrl) {
        history.replaceState({...state, [historyKey]: {...position, revalidate: true}}, '');
      }
    } catch (_) { /* A reload still avoids showing a stale list. */ }
    location.reload();
  });

  document.querySelectorAll('main form').forEach(form => {
    const cancel = () => {
      if (!pending) return;
      revision += 1;
      pending.abort();
      pending = null;
      link.removeAttribute('aria-busy');
      status.textContent = '筛选条件已更改，请提交后查看。';
    };
    form.addEventListener('input', cancel);
    form.addEventListener('change', cancel);
    form.addEventListener('submit', cancel);
  });

  async function loadMore() {
    if (pending || !link.hasAttribute('data-list-more') || link.hidden) return false;
    const current = ++revision;
    const controller = new AbortController();
    pending = controller;
    link.setAttribute('aria-busy', 'true');
    status.textContent = '正在加载…';
    try {
      const response = await fetch(link.href, { signal: controller.signal, credentials: 'same-origin', cache: 'no-store' });
      if (current !== revision) return false;
      const documentPage = new DOMParser().parseFromString(await response.text(), 'text/html');
      if (current !== revision) return false;
      if (response.status === 409) {
        const refresh = documentPage.querySelector('main .state.error a');
        if (!refresh || new URL(refresh.getAttribute('href'), location.href).origin !== location.origin) throw new Error('expired');
        link.href = new URL(refresh.getAttribute('href'), location.href).href;
        link.textContent = '重新查询';
        link.removeAttribute('data-list-more');
        status.textContent = '结果已更新，请重新查询。';
        return false;
      }
      if (!response.ok) throw new Error('request failed');
      const incoming = documentPage.querySelector('[data-list-content]');
      const next = documentPage.querySelector('[data-list-more]');
      if (documentPage.querySelector('main .state.error') || (!incoming && !documentPage.querySelector('main .state.empty'))) {
        throw new Error('unexpected response');
      }
      let target = document.querySelector('[data-list-content]');
      const hasItems = Boolean(incoming && incoming.children.length);
      if (hasItems) {
        if (!target) {
          target = incoming.cloneNode(false);
          link.parentElement.before(target);
        }
        target.append(...Array.from(incoming.children));
        document.querySelector('main .state.empty')?.remove();
      }
      if (next) {
        link.href = new URL(next.getAttribute('href'), location.href).href;
        status.textContent = hasItems ? '已加载更多。' : '本段内容已不可见，可以继续加载。';
      } else {
        status.textContent = '没有更多了。';
        if (document.activeElement === link) {
          status.tabIndex = -1;
          status.focus({preventScroll: true});
        }
        link.hidden = true;
      }
      loadedPages += 1;
      savePosition();
      return true;
    } catch (error) {
      if (current === revision && error.name !== 'AbortError') status.textContent = '加载失败，请重试。';
      return false;
    } finally {
      if (current === revision) {
        pending = null;
        link.removeAttribute('aria-busy');
      }
    }
  }

  link.addEventListener('click', event => {
    if (!link.hasAttribute('data-list-more')) return;
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    void loadMore();
  });

  if (navigation && (navigation.type === 'back_forward' || saved?.revalidate) && saved && saved.url === listUrl &&
      Number.isSafeInteger(saved.pages) && saved.pages >= 0 &&
      Number.isFinite(saved.y) && saved.y >= 0) {
    let cancelled = false;
    const cancelRestore = () => {
      cancelled = true;
      if (pending) {
        revision += 1;
        pending.abort();
        pending = null;
        link.removeAttribute('aria-busy');
        status.textContent = '已停止恢复，可以继续加载。';
      }
    };
    const events = ['pointerdown', 'keydown', 'wheel', 'touchstart'];
    events.forEach(name => document.addEventListener(name, cancelRestore, {once: true, passive: true}));
    (async () => {
      status.textContent = '正在恢复列表…';
      for (let i = 0; i < saved.pages && !cancelled; i += 1) {
        if (!await loadMore()) break;
      }
      events.forEach(name => document.removeEventListener(name, cancelRestore));
      if (!cancelled) {
        window.scrollTo(0, saved.y);
        savePosition();
      }
    })();
  }
})();
