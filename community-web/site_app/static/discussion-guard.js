(() => {
  const page = document.querySelector('[data-discussion-guard]');
  if (!page) return;
  const status = page.querySelector('[data-discussion-guard-status]');
  const message = status.querySelector('[data-discussion-guard-message]');
  const retry = status.querySelector('[data-discussion-guard-retry]');
  const reload = status.querySelector('[data-discussion-guard-reload]');
  const floors = [...page.querySelectorAll('.floor')];
  const projections = [...page.querySelectorAll('[data-discussion-projection]')];
  const researchLinks = [...page.querySelectorAll('[data-research-link]')];
  const identity = document.querySelector('header .account');
  const signature = page.dataset.discussionGuard;
  const viewer = page.dataset.discussionViewer;
  let sequence = 0;
  let pending = null;
  let active = true;

  function hide() {
    ++sequence;
    if (pending) pending.abort();
    pending = null;
    floors.forEach(floor => { floor.hidden = true; });
    researchLinks.forEach(link => { link.hidden = true; });
    if (identity) identity.hidden = true;
    status.hidden = false;
    status.removeAttribute('aria-busy');
    message.textContent = '正在核对讨论和当前账号…';
    retry.hidden = true;
    reload.hidden = true;
  }

  async function check() {
    if (!active || document.hidden) return;
    hide();
    const current = sequence;
    const controller = new AbortController();
    pending = controller;
    const timer = setTimeout(() => controller.abort(), 10000);
    status.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(location.pathname + location.search, {
        credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
        headers: { 'X-Discussion-View-Check': '1' },
      });
      if (!response.ok) throw new Error('check failed');
      const result = await response.json();
      if (current !== sequence || !active || document.hidden) return;
      if (typeof result.signature !== 'string' || !/^[0-9a-f]{64}$/.test(result.signature)) throw new Error('invalid check');
      if (result.viewer !== viewer) {
        message.textContent = '当前账号已变化，旧内容已隐藏。切回原账号可重试，或刷新讨论。';
        retry.hidden = false;
        reload.hidden = false;
      } else if (result.signature !== signature) {
        projections.forEach(part => { part.hidden = true; });
        floors.forEach(floor => { floor.hidden = false; });
        if (identity) identity.hidden = false;
        message.textContent = '讨论内容或权限已变化，旧正文、引用和附件已隐藏。请保存未提交的表单内容后刷新。';
        retry.hidden = false;
        reload.hidden = false;
      } else {
        projections.forEach(part => { part.hidden = false; });
        researchLinks.forEach(link => { link.hidden = false; });
        floors.forEach(floor => { floor.hidden = false; });
        if (identity) identity.hidden = false;
        status.hidden = true;
      }
    } catch (_) {
      if (current !== sequence) return;
      message.textContent = '暂时无法核对讨论，旧内容已隐藏。请重试或刷新。';
      retry.hidden = false;
      reload.hidden = false;
    } finally {
      clearTimeout(timer);
      if (current === sequence) { pending = null; status.removeAttribute('aria-busy'); }
    }
  }

  retry.addEventListener('click', check);
  reload.addEventListener('click', () => location.reload());
  window.addEventListener('blur', hide);
  window.addEventListener('focus', check);
  window.addEventListener('pagehide', () => { active = false; hide(); });
  window.addEventListener('pageshow', event => { active = true; if (event.persisted) void check(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) hide(); else void check(); });
  window.addEventListener('storage', event => {
    if (event.key === 'community-notification-change') void check();
  });
})();
