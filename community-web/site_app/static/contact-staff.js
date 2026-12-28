(() => {
  const page = document.querySelector('[data-contact-staff-private]');
  const status = document.querySelector('[data-contact-staff-status]');
  if (!page || !status) return;
  let generation = 0;
  function hide() {
    generation++;
    document.documentElement.classList.add('contact-staff-checking');
    status.hidden = false;
    status.textContent = '正在核对站务权限…';
  }
  async function check() {
    if (document.hidden) return;
    const current = ++generation;
    try {
      const response = await fetch('/api/v1/me', {credentials: 'same-origin', cache: 'no-store', redirect: 'error'});
      if (!response.ok) throw new Error('unavailable');
      const user = await response.json();
      if (user.handle !== page.dataset.privateOwner || !Array.isArray(user.roles) || !user.roles.includes('staff')) throw new Error('unavailable');
      if (current !== generation || document.hidden) return;
      status.hidden = true;
      document.documentElement.classList.remove('contact-staff-checking');
    } catch (_) {
      if (current !== generation) return;
      document.documentElement.classList.add('contact-staff-checking');
      status.hidden = false;
      status.textContent = '站务内容暂不可用，请核对账号和权限。';
    }
  }
  function recheck() { hide(); void check(); }
  window.addEventListener('blur', hide);
  window.addEventListener('focus', recheck);
  window.addEventListener('pageshow', recheck);
  document.addEventListener('visibilitychange', () => { if (document.hidden) hide(); else recheck(); });
  setInterval(() => void check(), 10000);
  void check();
})();
