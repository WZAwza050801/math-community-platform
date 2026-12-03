(() => {
  'use strict';

  // W8-14：纯客户端阅读偏好——密度、季节皮肤、首页模块显示。
  // 只改间距与装饰色，不改字号、行高、系统对比度与动效设置；
  // 偏好保存在本浏览器，不改变登录状态或内容权限。
  const densityKey = 'community:appearance:density';
  const skinKey = 'community:appearance:skin';
  const homeKey = 'community:appearance:home';
  const DENSITIES = ['comfortable', 'compact', 'spacious'];
  const SKINS = ['none', 'spring', 'summer', 'autumn', 'winter'];
  const HOME_MODULES = ['features', 'hot', 'stats'];
  const defaults = {density: 'comfortable', skin: 'none', hidden: []};

  function pick(values, value, fallback) {
    return values.includes(value) ? value : fallback;
  }

  function parseHidden(raw) {
    if (typeof raw !== 'string') return [];
    const seen = [];
    for (const part of raw.split(',')) {
      const name = part.trim();
      if (HOME_MODULES.includes(name) && !seen.includes(name)) seen.push(name);
    }
    return seen;
  }

  function readState(storage) {
    const state = {density: defaults.density, skin: defaults.skin, hidden: defaults.hidden.slice()};
    if (!storage || typeof storage.getItem !== 'function') return state;
    try {
      state.density = pick(DENSITIES, storage.getItem(densityKey), defaults.density);
      state.skin = pick(SKINS, storage.getItem(skinKey), defaults.skin);
      state.hidden = parseHidden(storage.getItem(homeKey));
    } catch (_) { /* 存储不可用时保持默认，页面仍可正常阅读。 */ }
    return state;
  }

  function applyTo(doc, state) {
    if (!doc || !state) return;
    const root = doc.documentElement;
    if (root) {
      root.dataset.density = pick(DENSITIES, state.density, defaults.density);
      root.dataset.skin = pick(SKINS, state.skin, defaults.skin);
    }
    const hidden = new Set(parseHidden(state.hidden.join(',')));
    const nodes = typeof doc.querySelectorAll === 'function' ? doc.querySelectorAll('[data-home-module]') : [];
    for (const node of Array.from(nodes || [])) {
      node.hidden = hidden.has(node.getAttribute('data-home-module'));
    }
  }

  function syncControls(doc, state) {
    const density = doc.querySelector('[data-appearance-density]');
    const skin = doc.querySelector('[data-appearance-skin]');
    if (density) density.value = state.density;
    if (skin) skin.value = state.skin;
    const hidden = new Set(state.hidden);
    for (const box of Array.from(doc.querySelectorAll('[data-appearance-home-module]') || [])) {
      box.checked = !hidden.has(box.value);
    }
  }

  function persist(storage, key, value) {
    if (!storage || typeof storage.setItem !== 'function') return false;
    try { storage.setItem(key, value); return true; } catch (_) { return false; }
  }

  function start(doc, win) {
    const storage = win && win.localStorage ? win.localStorage : null;
    let state = readState(storage);
    applyTo(doc, state);

    const wire = () => {
      applyTo(doc, state);  // 正文此时才解析完，首页模块开关需要在这里再应用一次
      syncControls(doc, state);
      const density = doc.querySelector('[data-appearance-density]');
      const skin = doc.querySelector('[data-appearance-skin]');
      const boxes = Array.from(doc.querySelectorAll('[data-appearance-home-module]') || []);
      const status = doc.querySelector('[data-appearance-prefs-status]');
      if (!density || !skin || !boxes.length || !status) return;
      density.disabled = false;
      skin.disabled = false;
      for (const box of boxes) box.disabled = false;
      status.textContent = '';
      density.addEventListener('change', () => {
        state = Object.assign({}, state, {density: pick(DENSITIES, density.value, defaults.density)});
        applyTo(doc, state);
        status.textContent = persist(storage, densityKey, state.density)
          ? '行距密度已保存到本浏览器。' : '仅在当前页面生效；浏览器存储不可用。';
      });
      skin.addEventListener('change', () => {
        state = Object.assign({}, state, {skin: pick(SKINS, skin.value, defaults.skin)});
        applyTo(doc, state);
        status.textContent = persist(storage, skinKey, state.skin)
          ? '季节皮肤已保存到本浏览器。' : '仅在当前页面生效；浏览器存储不可用。';
      });
      for (const box of boxes) {
        box.addEventListener('change', () => {
          const hidden = new Set(state.hidden);
          if (box.checked) hidden.delete(box.value);
          else hidden.add(box.value);
          state = Object.assign({}, state, {hidden: HOME_MODULES.filter(name => hidden.has(name))});
          applyTo(doc, state);
          status.textContent = persist(storage, homeKey, state.hidden.join(','))
            ? '首页显示设置已保存到本浏览器。' : '仅在当前页面生效；浏览器存储不可用。';
        });
      }
    };

    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', wire, {once: true});
    else wire();

    if (win && typeof win.addEventListener === 'function') {
      win.addEventListener('storage', event => {
        if (event.key !== null && ![densityKey, skinKey, homeKey].includes(event.key)) return;
        state = readState(storage);
        applyTo(doc, state);
        syncControls(doc, state);
      });
    }
    return {state: () => state};
  }

  const api = Object.freeze({pick, parseHidden, readState, applyTo, syncControls, start,
    keys: Object.freeze({density: densityKey, skin: skinKey, home: homeKey}),
    values: Object.freeze({densities: DENSITIES, skins: SKINS, modules: HOME_MODULES})});
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else if (typeof document !== 'undefined') {
    start(document, typeof window === 'undefined' ? null : window);
  }
})();
