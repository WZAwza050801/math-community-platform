(() => {
  const modeKey = 'community:appearance:mode';
  const privacyKey = 'community:appearance:privacy';
  const validMode = value => ['system', 'light', 'dark'].includes(value) ? value : 'system';
  let mode = 'system', privacy = false;
  try {
    mode = validMode(localStorage.getItem(modeKey));
    privacy = localStorage.getItem(privacyKey) === '1';
  } catch (_) { /* Current page still uses the system appearance. */ }
  const system = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function apply() {
    document.documentElement.dataset.colorScheme = mode === 'system' ? (system && system.matches ? 'dark' : 'light') : mode;
    document.documentElement.dataset.privacy = privacy ? 'on' : 'off';
    const identity = document.querySelector('[data-private-identity]');
    const badge = document.querySelector('[data-unread-badge]');
    if (identity) {
      if (privacy) identity.setAttribute('aria-label', '我的');
      else identity.removeAttribute('aria-label');
    }
    if (badge) {
      if (privacy) badge.setAttribute('aria-label', '通知');
      else badge.removeAttribute('aria-label');
    }
    const select = document.querySelector('[data-appearance-mode]');
    const checkbox = document.querySelector('[data-appearance-privacy]');
    if (select) select.value = mode;
    if (checkbox) checkbox.checked = privacy;
  }
  function persist(key, value) {
    try { localStorage.setItem(key, value); return true; } catch (_) { return false; }
  }
  apply();
  const systemChanged = () => { if (mode === 'system') apply(); };
  if (system && system.addEventListener) system.addEventListener('change', systemChanged);
  else if (system && system.addListener) system.addListener(systemChanged);
  window.addEventListener('storage', event => {
    if (event.key === null) { mode = 'system'; privacy = false; }
    else if (event.key === modeKey) mode = validMode(event.newValue);
    else if (event.key === privacyKey) privacy = event.newValue === '1';
    else return;
    apply();
  });
  document.addEventListener('DOMContentLoaded', () => {
    apply();
    const select = document.querySelector('[data-appearance-mode]');
    const checkbox = document.querySelector('[data-appearance-privacy]');
    const status = document.querySelector('[data-appearance-status]');
    if (!status) return;
    if (select) select.disabled = false;
    if (checkbox) checkbox.disabled = false;
    status.textContent = '';
    select?.addEventListener('change', () => {
      mode = validMode(select.value);
      apply();
      status.textContent = persist(modeKey, mode) ? '外观已保存到本浏览器。' : '仅在当前页面生效；浏览器存储不可用。';
    });
    checkbox?.addEventListener('change', () => {
      privacy = checkbox.checked;
      apply();
      status.textContent = persist(privacyKey, privacy ? '1' : '0') ? '页头显示设置已保存到本浏览器。' : '仅在当前页面生效；浏览器存储不可用。';
    });
  });
})();
