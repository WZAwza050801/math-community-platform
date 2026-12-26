(() => {
  const root = document.querySelector('.ac-layout');
  if (!root) return;
  const foldKey = 'community:account:fold';
  const sceneKey = 'community:home:scene-mode';
  const foldButton = root.querySelector('[data-fold]');
  const foldSetting = root.querySelector('[data-fold-setting]');
  const scene = root.querySelector('[data-scene-mode]');
  const status = root.querySelector('[data-appearance-status]');

  function save(key, value) {
    try {
      localStorage.setItem(key, value);
      if (status) status.textContent = '已保存到本浏览器。';
    } catch {
      if (status) status.textContent = '浏览器存储不可用，设置无法保存。';
    }
  }
  function fold(value) {
    root.classList.toggle('folded', value);
    foldButton.setAttribute('aria-pressed', String(value));
    foldButton.setAttribute('aria-label', value ? '展开侧栏' : '折叠侧栏');
    if (foldSetting) foldSetting.checked = value;
  }
  function toggleFold() {
    const next = !root.classList.contains('folded');
    fold(next);
    save(foldKey, next ? '1' : '0');
  }
  foldButton.addEventListener('click', toggleFold);
  if (foldSetting) {
    foldSetting.disabled = false;
    foldSetting.addEventListener('change', toggleFold);
  }
  if (scene) {
    scene.disabled = false;
    scene.addEventListener('change', () => save(sceneKey, scene.value));
  }
  function restore() {
    try {
      fold(localStorage.getItem(foldKey) === '1');
      if (scene) {
        const mode = localStorage.getItem(sceneKey);
        scene.value = ['rotate', 'static'].includes(mode) ? mode : 'fixed';
      }
    } catch { fold(false); }
  }
  restore();

  const toggles = root.querySelectorAll('.ac-mast button[aria-controls]');
  const side = root.querySelector('#ac-side');
  const nav = side.querySelector('nav');
  function showCurrent() {
    const link = nav.querySelector('[aria-current]');
    if (!link || !nav.clientHeight) return;
    if (link.offsetTop < nav.scrollTop || link.offsetTop + link.offsetHeight > nav.scrollTop + nav.clientHeight) {
      const staff = link.pathname.startsWith('/staff/');
      nav.scrollTop = Math.max(0, link.offsetTop - nav.clientHeight * (staff ? .3 : .55));
    }
  }
  showCurrent();
  function setMenu(active) {
    for (const button of toggles) {
      const target = document.getElementById(button.getAttribute('aria-controls'));
      button.setAttribute('aria-expanded', String(button === active));
      target.classList.toggle('open', button === active);
      if (active === button) {
        const focus = target.querySelector('a[aria-current]') || target.querySelector('input, a');
        focus?.focus({preventScroll: true});
        showCurrent();
      }
    }
  }
  for (const button of toggles) {
    button.addEventListener('click', () => setMenu(button.getAttribute('aria-expanded') === 'true' ? null : button));
  }
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    root.querySelector('.ac-mast button[aria-expanded="true"]')?.focus();
    setMenu(null);
  });
  document.addEventListener('click', event => {
    if (!event.target.closest('#ac-side, .ac-mast')) setMenu(null);
  });

  matchMedia('(max-width: 900px)').addEventListener?.('change', () => {
    setMenu(null);
    showCurrent();
  });

  // Keep the system appearance controls as the source of truth.
  document.addEventListener('DOMContentLoaded', () => {
    for (const select of root.querySelectorAll('[data-segment]')) {
      if (select.disabled) continue;
      const group = document.createElement('div');
      group.className = 'ac-segment';
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', select.getAttribute('aria-label'));
      function sync() {
        Array.from(group.children).forEach((button, i) =>
          button.setAttribute('aria-pressed', String(i === select.selectedIndex)));
      }
      for (const option of select.options) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = option.textContent;
        button.addEventListener('click', () => {
          select.value = option.value;
          select.dispatchEvent(new Event('change', {bubbles: true}));
          sync();
        });
        group.append(button);
      }
      select.hidden = true;
      select.after(group);
      sync();
      window.addEventListener('storage', sync);
    }
  });
  window.addEventListener('storage', event => {
    if (!event.key || [foldKey, sceneKey].includes(event.key)) restore();
  });
})();
