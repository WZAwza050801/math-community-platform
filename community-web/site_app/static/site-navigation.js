document.querySelectorAll('[data-sections-menu]').forEach(menu => {
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
});

(() => {
  try {
    if (sessionStorage.getItem('community-notification-pending')) {
      sessionStorage.removeItem('community-notification-pending');
      localStorage.setItem('community-notification-change', Date.now() + '-' + Math.random());
    }
  } catch (_) {}
  document.querySelectorAll('[data-notification-read], form[action="/login"], form[action="/logout"]').forEach(form => form.addEventListener('submit', () => {
    try { sessionStorage.setItem('community-notification-pending', '1'); } catch (_) {}
  }));
  const badge = document.querySelector('[data-unread-badge]');
  if (!badge) return;
  let generation = 0, active = true, interval;
  async function refresh() {
    if (!active) return;
    const current = ++generation;
    badge.textContent = '通知';
    try {
      const response = await fetch('/api/v1/me/notifications/summary', {credentials: 'same-origin', cache: 'no-store'});
      if (current !== generation) return;
      if (response.status === 401 || response.status === 403) { active = false; clearInterval(interval); return; }
      if (!response.ok) return;
      const value = await response.json();
      if (current !== generation) return;
      if (value.handle !== badge.dataset.viewerHandle) { active = false; clearInterval(interval); return; }
      if (!Number.isSafeInteger(value.count) || value.count < 0) return;
      badge.textContent = value.count ? '通知（' + value.count + '）' : '通知';
      badge.hidden = false;
      document.querySelectorAll('[data-account-unread]').forEach(node => {
        node.textContent = String(value.count);
        node.hidden = node.tagName === 'SMALL' && !value.count;
      });
    } catch (_) {}
  }
  window.addEventListener('storage', event => { if (event.key === 'community-notification-change') void refresh(); });
  window.addEventListener('focus', () => { if (!document.hidden) void refresh(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
  interval = setInterval(() => { if (!document.hidden) void refresh(); }, 60000);
  void refresh();
})();
