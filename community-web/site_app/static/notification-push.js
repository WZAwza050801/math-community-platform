/* L189 W8-10：系统推送与闪标题。
 *
 * 三条规则：
 * 1. 逐项授权 —— 闪标题、应用角标、桌面通知各一个开关，默认全关，偏好只存本浏览器。
 * 2. 跨标签一致 —— 偏好与最近一次计数写 localStorage，storage 事件让所有标签同步。
 * 3. 不泄露受限正文 —— 通知正文只有固定计数文案，绝不读取或显示主题标题、楼层摘要。
 */
(() => {
  const PREFS_KEY = 'community-push-prefs';
  const LAST_KEY = 'community-push-last';
  const FIELDS = ['title', 'badge', 'desktop'];
  const DEFAULTS = {title: false, badge: false, desktop: false};
  const BASE_TITLE = document.title;
  let lastCount = -1;
  let badgeShown = false;
  let pollTimer = null;
  let active = true;

  function storage() {
    try { return window.localStorage; } catch (_) { return null; }
  }

  function readPrefs() {
    const store = storage();
    if (!store) return {...DEFAULTS};
    try {
      const raw = JSON.parse(store.getItem(PREFS_KEY) || '{}');
      const value = {...DEFAULTS};
      for (const field of FIELDS) value[field] = raw[field] === true;
      return value;
    } catch (_) {
      return {...DEFAULTS};
    }
  }

  function writePrefs(prefs) {
    const store = storage();
    if (!store) return;
    try { store.setItem(PREFS_KEY, JSON.stringify(prefs)); } catch (_) {}
  }

  function statusFor(root, message) {
    const status = root && root.querySelector ? root.querySelector('[data-push-status]') : null;
    if (status) status.textContent = message;
  }

  function syncInputs(root, prefs) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll('[data-push-toggle]').forEach(input => {
      if (FIELDS.includes(input.getAttribute('data-push-toggle'))) {
        input.checked = prefs[input.getAttribute('data-push-toggle')] === true;
      }
    });
  }

  function applyTitle(prefs, count) {
    if (prefs.title && count > 0) document.title = '(' + count + ') ' + BASE_TITLE;
    else if (document.title !== BASE_TITLE) document.title = BASE_TITLE;
  }

  function applyBadge(prefs, count) {
    const nav = navigator;
    if (!nav) return;
    const wanted = prefs.badge && count > 0;
    if (!wanted && !badgeShown) return;  // 从未开启过就不要碰系统角标。
    try {
      if (wanted && typeof nav.setAppBadge === 'function') {
        nav.setAppBadge(count);
        badgeShown = true;
      } else if (typeof nav.clearAppBadge === 'function') {
        nav.clearAppBadge();
        badgeShown = false;
      }
    } catch (_) {}
  }

  function notify(prefs, count) {
    if (!prefs.desktop || count <= 0) return;
    if (typeof Notification !== 'function' || Notification.permission !== 'granted') return;
    // 固定文案：不含主题标题、楼层摘要或任何正文片段。
    try {
      new Notification('数学社区', {body: '你有 ' + count + ' 条未读通知，请到站内查看。', tag: 'community-unread'});
    } catch (_) {}
  }

  function apply(prefs, count, {announce = false} = {}) {
    applyTitle(prefs, count);
    applyBadge(prefs, count);
    if (announce) notify(prefs, count);
  }

  function settingsRoot() {
    return document.querySelector('[data-push-settings]');
  }

  async function requestDesktopPermission(prefs, root) {
    if (prefs.desktop && typeof Notification === 'function' && Notification.permission !== 'granted') {
      if (Notification.permission === 'denied') {
        prefs.desktop = false;
        writePrefs(prefs);
        return '浏览器已拒绝桌面通知；请在浏览器的网站设置中允许后再打开此项。';
      }
      let granted = false;
      try { granted = (await Notification.requestPermission()) === 'granted'; } catch (_) {}
      if (!granted) {
        prefs.desktop = false;
        writePrefs(prefs);
        return '未获得浏览器授权，桌面通知保持关闭。';
      }
    }
    return '';
  }

  function bindSettings(root, getCount) {
    if (!root || !root.querySelectorAll) return;
    syncInputs(root, readPrefs());
    root.querySelectorAll('[data-push-toggle]').forEach(input => {
      input.addEventListener('change', async () => {
        const field = input.getAttribute('data-push-toggle');
        if (!FIELDS.includes(field)) return;
        const prefs = readPrefs();
        prefs[field] = input.checked === true;
        writePrefs(prefs);
        let refusal = '';
        if (field === 'desktop' && prefs.desktop) {
          refusal = await requestDesktopPermission(prefs, root);
          if (refusal) input.checked = false;
        }
        if (field === 'desktop') {
          statusFor(root, refusal || (prefs.desktop
            ? '桌面通知已开启；只提示未读条数，不包含任何正文或标题。'
            : '桌面通知已关闭。'));
          // 显式开启时给一次固定文案的回执（同一 tag 会被系统替换，不叠加）。
          if (prefs.desktop && !refusal) notify(prefs, getCount());
        }
        apply(prefs, getCount());
        try { window.localStorage.setItem(LAST_KEY, String(getCount())); } catch (_) {}
      });
    });
  }

  // 计数只来自 /api/v1/me/notifications/summary 的 count；该接口不返回任何通知内容。
  async function refresh(root) {
    if (!active) return;
    try {
      const response = await fetch('/api/v1/me/notifications/summary', {
        credentials: 'same-origin', cache: 'no-store', headers: {'Accept': 'application/json'}
      });
      if (!response.ok) {
        if (response.status === 401 || response.status === 403) {
          active = false;
          if (pollTimer) clearInterval(pollTimer);
        }
        return;
      }
      const value = await response.json();
      if (!value || !Number.isSafeInteger(value.count) || value.count < 0) return;
      const count = value.count;
      const prefs = readPrefs();
      const increased = lastCount >= 0 && count > lastCount;
      apply(prefs, count, {announce: increased});
      lastCount = count;
      try { window.localStorage.setItem(LAST_KEY, String(count)); } catch (_) {}
      if (root) {
        const summary = root.querySelector('[data-push-count]');
        if (summary) summary.textContent = count ? '当前未读 ' + count + ' 条。' : '当前没有未读通知。';
      }
    } catch (_) {}
  }

  const badge = document.querySelector('[data-unread-badge]');
  const root = settingsRoot();
  if (badge) {
    bindSettings(root, () => (lastCount >= 0 ? lastCount : 0));
    window.addEventListener('storage', event => {
      if (event.key !== PREFS_KEY) return;
      const prefs = readPrefs();
      syncInputs(root, prefs);
      apply(prefs, lastCount >= 0 ? lastCount : 0);
    });
    window.addEventListener('focus', () => { if (!document.hidden) void refresh(root); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(root); });
    pollTimer = setInterval(() => { if (!document.hidden) void refresh(root); }, 60000);
    void refresh(root);
  }
})();
