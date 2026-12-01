(() => {
  const status = document.getElementById('research-recheck-status');
  let channel = null;
  let storageAvailable = false;
  try { channel = new BroadcastChannel('research-session-change-l184'); } catch (_) {}
  try { localStorage.setItem('research-session-probe-l184', '1'); localStorage.removeItem('research-session-probe-l184'); storageAvailable = true; } catch (_) {}
  function notify() {
    try { channel?.postMessage('changed'); } catch (_) {}
    try { localStorage.setItem('research-session-change-l184', `${Date.now()}-${Math.random()}`); } catch (_) {}
  }
  document.addEventListener('submit', event => {
    const action = event.target?.getAttribute('action');
    if (action === '/login' || action === '/logout') notify();
  });
  notify();
  if (!status) return;
  const root = document.documentElement;
  let generation = 0;
  function hide() {
    generation++;
    root.classList.add('research-rechecking');
    status.hidden = false;
    status.textContent = '正在核对访问权限…';
  }
  async function check() {
    if (document.hidden) return;
    const current = ++generation;
    try {
      let target;
      if (location.pathname.startsWith('/problems/')) {
        const uid = decodeURIComponent(location.pathname.slice('/problems/'.length));
        if (!uid || uid.includes('/')) throw new Error('invalid problem');
        target = '/api/v1/problems/' + encodeURIComponent(uid);
      } else if (location.pathname !== '/problems' && location.pathname !== '/search') {
        const path = location.pathname;
        let kind, uid = '';
        if (path === '/internal/problem-index') kind = 'index';
        else if (path === '/internal/editorial') kind = 'editorial_queue';
        else if (path.startsWith('/internal/editorial/')) { kind = 'editorial'; uid = decodeURIComponent(path.slice('/internal/editorial/'.length)); }
        else if (path === '/internal/cards') kind = 'cards';
        else if (path.startsWith('/internal/cards/')) { kind = 'card'; uid = decodeURIComponent(path.slice('/internal/cards/'.length)); }
        else throw new Error('invalid page');
        target = '/api/v1/research-page-access?' + new URLSearchParams({kind, uid});
      }
      if (target) {
        const response = await fetch(target, {
          credentials: 'same-origin', cache: 'no-store', redirect: 'error'
        });
        if (!response.ok) throw new Error('unavailable');
      }
      // The earlier problem response may have been authorized for a session
      // that changed while the response was in transit.
      const session = await fetch('/api/v1/me', {credentials: 'same-origin', cache: 'no-store', redirect: 'error'});
      if (!session.ok) throw new Error('unavailable');
      const viewer = await session.json();
      if (!status.dataset.researchOwner || viewer.forumUserId !== status.dataset.researchOwner ||
          viewer.emailVerified !== true || viewer.campusEligible !== true ||
          !Array.isArray(viewer.roles) || !viewer.roles.includes('archive_editor')) throw new Error('unavailable');
      if (current !== generation || document.hidden) return;
      status.hidden = true;
      root.classList.remove('research-rechecking');
    } catch (_) {
      if (current !== generation) return;
      root.classList.add('research-rechecking');
      status.hidden = false;
      status.textContent = '内容暂不可用，请核对账号权限后重试。';
    }
  }
  window.addEventListener('blur', hide);
  function recheck() { hide(); void check(); }
  if (channel) channel.onmessage = recheck;
  window.addEventListener('storage', event => { if (event.key === 'research-session-change-l184') recheck(); });
  window.addEventListener('focus', recheck);
  window.addEventListener('online', recheck);
  window.addEventListener('pagehide', hide);
  window.addEventListener('pageshow', () => { hide(); void check(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) hide(); else recheck(); });
  if (!channel && !storageAvailable) setInterval(recheck, 2000);
  void check();
})();
