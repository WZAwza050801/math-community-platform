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
        const problem = location.pathname.slice('/problems/'.length);
        const evidence = status.dataset.trialMember === '1'
          ? problem.match(/^([^/]+)\/evidence\/([A-Za-z0-9_-]{1,200})$/) : null;
        const progress = status.dataset.trialMember === '1' && status.dataset.progressVersion
          ? problem.match(/^([^/]+)\/progress(?:\/([A-Za-z0-9_-]+))?$/) : null;
        if (progress) {
          const uid = decodeURIComponent(progress[1]);
          if (!uid || uid.includes('/')) throw new Error('invalid problem');
          const query = new URLSearchParams({version: status.dataset.progressVersion, entry: progress[2] || ''});
          target = '/api/v1/problems/' + encodeURIComponent(uid) + '/progress/access?' + query;
        } else if (evidence) {
          const evidenceUid = decodeURIComponent(evidence[1]);
          if (!evidenceUid) throw new Error('invalid evidence');
          target = '/api/v1/problems/' + encodeURIComponent(evidenceUid) + '/evidence/' + evidence[2] + '/access'
            + (status.dataset.evidenceBibliographicOnly === '1' ? '?bibliographic_only=1' : '');
        } else {
          const uid = decodeURIComponent(status.dataset.trialMember === '1' ? problem.replace(/\/correction$/, '') : problem);
          if (!uid || uid.includes('/')) throw new Error('invalid problem');
          target = '/api/v1/problems/' + encodeURIComponent(uid);
        }
      } else if (location.pathname !== '/problems' && location.pathname !== '/search') {
        const path = location.pathname;
        let kind, uid = '';
        if (path === '/internal/problem-index') kind = 'index';
        else if (path === '/internal/editorial') kind = 'editorial_queue';
        else if (path.startsWith('/internal/editorial/')) { kind = 'editorial'; uid = decodeURIComponent(path.slice('/internal/editorial/'.length)); }
        else if (path === '/internal/cards') kind = 'cards';
        else if (path.startsWith('/internal/cards/')) { kind = 'card'; uid = decodeURIComponent(path.slice('/internal/cards/'.length)); }
        else if (status.dataset.trialMember !== '1') throw new Error('invalid page');
        if (kind) target = '/api/v1/research-page-access?' + new URLSearchParams({kind, uid});
      }
      if (!target && status.dataset.trialMember === '1') target = '/api/v1/campus-trial-access';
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
      const schoolRequired = status.dataset.trialMember !== '1' || status.dataset.trialAnyEmail !== '1';
      if (!status.dataset.researchOwner || viewer.forumUserId !== status.dataset.researchOwner ||
          viewer.emailVerified !== true || (schoolRequired && viewer.campusEligible !== true) ||
          !Array.isArray(viewer.roles) || (status.dataset.trialMember !== '1' && !viewer.roles.includes('archive_editor'))) throw new Error('unavailable');
      if (status.dataset.campusRoles) {
        const roles = JSON.parse(status.dataset.campusRoles);
        if (roles.length !== viewer.roles.length || roles.some(role => !viewer.roles.includes(role))) {
          throw new Error('permissions changed');
        }
      }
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
  recheck();
})();
