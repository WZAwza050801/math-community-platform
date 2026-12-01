(() => {
  const status = document.getElementById('public-catalog-status');
  const initial = document.getElementById('public-catalog-initial');
  if (!status || !initial) return;
  const root = document.documentElement;
  let generation = 0;
  function hide() {
    generation++;
    root.classList.add('public-catalog-rechecking');
    status.hidden = false;
    status.textContent = '正在核对已发布内容…';
  }
  const fields = item => [item.problem_id, item.reviewed_version, item.title,
    item.one_sentence, item.primary_domain, item.open_status];
  function canonical(value) {
    if (Array.isArray(value)) return value.map(canonical);
    if (value && typeof value === 'object')
      return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
    return value;
  }
  async function check() {
    if (document.hidden) return;
    const current = ++generation;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
      const expected = JSON.parse(initial.textContent);
      const target = expected.kind === 'detail'
        ? '/api/v1/published-problems/' + encodeURIComponent(expected.item.problem_id)
        : '/api/v1/published-problems?' + new URLSearchParams({q: expected.query, domain: expected.domain, page: String(expected.page)});
      const response = await fetch(target, {credentials: 'same-origin', cache: 'no-store',
        redirect: 'error', signal: controller.signal});
      if (!response.ok) throw new Error('unavailable');
      const actual = await response.json();
      if (expected.kind === 'detail') {
        if (JSON.stringify(canonical(actual)) !== JSON.stringify(canonical(expected.item)))
          throw new Error('changed');
      } else if (actual.page !== expected.page || actual.total !== expected.total ||
                 JSON.stringify(actual.items.map(fields)) !== JSON.stringify(expected.items.map(fields))) {
        throw new Error('changed');
      }
      if (current !== generation || document.hidden) return;
      status.hidden = true;
      root.classList.remove('public-catalog-rechecking');
    } catch (_) {
      if (current !== generation) return;
      root.classList.add('public-catalog-rechecking');
      status.hidden = false;
      status.textContent = '已发布内容已变化或暂不可用，请刷新后重试。';
    } finally {
      clearTimeout(timer);
    }
  }
  function recheck() { hide(); void check(); }
  window.addEventListener('blur', hide);
  window.addEventListener('focus', recheck);
  window.addEventListener('pagehide', hide);
  window.addEventListener('pageshow', recheck);
  window.addEventListener('online', recheck);
  document.addEventListener('visibilitychange', () => { if (document.hidden) hide(); else recheck(); });
  void check();
})();
