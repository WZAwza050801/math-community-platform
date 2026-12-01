(() => {
  const box = document.querySelector('[data-catalog-backlinks]');
  if (!box) return;
  const list = box.querySelector('ul');
  const more = box.querySelector('[data-catalog-more]');
  const message = box.querySelector('[data-catalog-message]');
  let generation = 0, nextPage = null;
  function hide() {
    generation++; box.hidden = true; list.replaceChildren();
    nextPage = null; more.hidden = true; message.hidden = true;
  }
  async function load(page, current) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    more.disabled = true;
    try {
      const url = '/api/v1/discussions/' + encodeURIComponent(box.dataset.catalogBacklinks) +
        '/published-problems?' + new URLSearchParams({page: String(page)});
      const response = await fetch(url, {credentials: 'same-origin', cache: 'no-store',
        redirect: 'error', signal: controller.signal});
      if (!response.ok) throw new Error('unavailable');
      const data = await response.json();
      if (current !== generation || document.hidden || !Array.isArray(data.items)) return;
      for (const item of data.items) {
        if (typeof item.problemId !== 'string' || typeof item.title !== 'string') continue;
        const row = document.createElement('li');
        const link = document.createElement('a');
        link.href = '/published-problems/' + encodeURIComponent(item.problemId);
        link.textContent = item.title;
        row.append(link); list.append(row);
      }
      nextPage = Number.isInteger(data.nextPage) && data.nextPage === page + 1 ? data.nextPage : null;
      more.hidden = nextPage === null;
      message.hidden = true;
      box.hidden = !list.childElementCount && nextPage === null;
    } catch (_) {
      if (current !== generation) return;
      hide();
      box.hidden = false;
      message.hidden = false;
      message.textContent = '关联问题暂不可用，请切回页面或刷新后重试。';
    } finally {
      clearTimeout(timeout);
      more.disabled = false;
    }
  }
  function check() { hide(); if (!document.hidden) void load(0, generation); }
  more.addEventListener('click', () => { if (nextPage !== null) void load(nextPage, generation); });
  window.addEventListener('blur', hide);
  window.addEventListener('pagehide', hide);
  window.addEventListener('focus', check);
  window.addEventListener('pageshow', check);
  window.addEventListener('online', check);
  document.addEventListener('visibilitychange', () => { if (document.hidden) hide(); else check(); });
  check();
})();
