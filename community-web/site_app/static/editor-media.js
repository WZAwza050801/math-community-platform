/* L189 W8-07：外站媒体默认只给链接；点击「加载」表示同意后才创建播放器。
 * 加载失败时保留链接并给出可读提示，键盘焦点不丢失。
 */
(() => {
  'use strict';

  const SAFE_PROTOCOLS = new Set(['http:', 'https:']);

  function safeUrl(value) {
    try {
      const url = new URL(value, location.href);
      return SAFE_PROTOCOLS.has(url.protocol) ? url : null;
    } catch (_) {
      return null;
    }
  }

  function containerOf(button) {
    return button.closest('[data-external-media]') || button.parentNode;
  }

  function report(container, message) {
    const status = container && container.querySelector ?
      container.querySelector('.external-media-status') : null;
    if (status) status.textContent = message;
  }

  function linkOf(container) {
    return container && container.querySelector ?
      container.querySelector('.external-media-link') : null;
  }

  function focusOrLink(element, link) {
    try {
      element.focus();
      if (document.activeElement === element) return;
    } catch (_) { /* 某些浏览器不支持对媒体元素聚焦 */ }
    if (link) { try { link.focus(); } catch (_) { /* 忽略 */ } }
  }

  function loadMedia(button) {
    const kind = button.dataset.loadMedia;
    if (kind !== 'video' && kind !== 'audio') return;
    const source = safeUrl(button.dataset.mediaSrc || '');
    if (!source) return;
    const container = containerOf(button);
    const link = linkOf(container);
    const label = button.dataset.mediaLabel || (kind === 'video' ? '外站视频' : '外站音频');
    const media = document.createElement(kind);
    media.className = 'editor-media';
    media.controls = true;
    media.preload = 'metadata';
    media.src = source.href;
    media.setAttribute('aria-label', label);
    media.addEventListener('error', () => {
      media.remove();
      report(container, '外站' + (kind === 'video' ? '视频' : '音频')
        + '无法加载，可能已被撤下或当前网络不可达；请使用旁边的链接在新窗口打开。');
      if (link) { try { link.focus(); } catch (_) { /* 忽略 */ } }
    }, { once: true });
    button.replaceWith(media);
    report(container, '已按你的选择加载外站' + (kind === 'video' ? '视频' : '音频') + '。');
    focusOrLink(media, link);
  }

  function loadBili(button) {
    let url;
    try { url = new URL(button.dataset.biliPlayer); } catch (_) { return; }
    const bvid = url.searchParams.get('bvid');
    const aid = url.searchParams.get('aid');
    const page = url.searchParams.get('page');
    if (url.protocol !== 'https:' || url.hostname !== 'player.bilibili.com' || url.port ||
        url.pathname !== '/player.html' || !/^[1-9][0-9]{0,3}$/.test(page || '') ||
        !((bvid && /^BV[0-9A-Za-z]{10}$/.test(bvid) && !aid) ||
          (aid && /^[1-9][0-9]{0,15}$/.test(aid) && !bvid))) return;
    const container = containerOf(button);
    const link = linkOf(container);
    const frame = document.createElement('iframe');
    frame.className = 'editor-bili-frame';
    frame.title = 'B站视频播放器（来自 bilibili.com）';
    frame.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-presentation');
    frame.setAttribute('allow', 'autoplay; fullscreen; picture-in-picture');
    frame.setAttribute('allowfullscreen', '');
    frame.src = `https://player.bilibili.com/player.html?${bvid ? 'bvid=' + bvid : 'aid=' + aid}&page=${page}&autoplay=1`;
    button.replaceWith(frame);
    report(container, '已按你的选择加载 B 站播放器；如未出现画面，请使用旁边的链接在 B 站打开。');
    if (link) { try { link.focus(); } catch (_) { /* 忽略 */ } }
  }

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-load-media], [data-bili-player]');
    if (!button || button.disabled) return;
    if (button.hasAttribute('data-bili-player')) loadBili(button);
    else loadMedia(button);
  });
})();
