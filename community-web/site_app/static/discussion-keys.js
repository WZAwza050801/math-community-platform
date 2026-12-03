(() => {
  'use strict';

  // W8-22：只在有「上一段 / 下一段」链接的窗口页生效；输入控件、选择文本、
  // 输入法组合、修饰键与长按一律不接管，避免与阅读、复制和编辑冲突。
  const PREV_LABEL = '上一段';
  const NEXT_LABEL = '下一段';
  const KEYS = 'ArrowLeft ArrowRight';

  function decide(event, context) {
    if (!event || !context) return null;
    if (event.defaultPrevented || event.isComposing || event.keyCode === 229) return null;
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) return null;
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return null;
    if (context.editable || context.hasSelection) return null;
    const href = event.key === 'ArrowLeft' ? context.prevHref : context.nextHref;
    return typeof href === 'string' && href.charAt(0) === '/' && href.length > 1 ? href : null;
  }

  function hrefFor(navs, label) {
    const list = Array.from(navs || []).reverse();
    for (const nav of list) {
      const anchors = nav && typeof nav.querySelectorAll === 'function'
        ? Array.from(nav.querySelectorAll('a[href]')) : [];
      for (const anchor of anchors) {
        if ((anchor.textContent || '').trim() !== label) continue;
        const href = anchor.getAttribute('href');
        if (typeof href === 'string' && href.charAt(0) === '/' && href.length > 1) return href;
      }
    }
    return null;
  }

  function contextFrom(doc, target) {
    const element = target && target.nodeType === 1 ? target : null;
    let editable = false;
    if (element) {
      editable = Boolean((typeof element.closest === 'function' && element.closest('input, textarea, select')) ||
        element.isContentEditable);
    }
    let hasSelection = false;
    try {
      const selection = typeof doc.getSelection === 'function' ? doc.getSelection() : null;
      hasSelection = Boolean(selection && !selection.isCollapsed && String(selection).length > 0);
    } catch (_) { hasSelection = false; }
    return {editable, hasSelection};
  }

  function start(doc) {
    if (!doc || typeof doc.querySelectorAll !== 'function') return null;
    const navs = doc.querySelectorAll('nav.discussion-pager');
    if (!navs || !navs.length) return null;
    const prevHref = hrefFor(navs, PREV_LABEL);
    const nextHref = hrefFor(navs, NEXT_LABEL);
    if (!prevHref && !nextHref) return null;
    for (const nav of Array.from(navs)) {
      if (nav.getAttribute('aria-keyshortcuts') !== KEYS) nav.setAttribute('aria-keyshortcuts', KEYS);
    }
    const withLinks = Array.from(navs).filter(nav => typeof nav.querySelector === 'function' && nav.querySelector('a[href]'));
    if (typeof doc.createElement === 'function') {
      for (const nav of withLinks) {
        if (nav.querySelector('.discussion-pager__keys')) continue;
        const hint = doc.createElement('span');
        hint.className = 'discussion-pager__keys';
        hint.setAttribute('aria-hidden', 'true');
        hint.title = '方向键 ← 上一段，→ 下一段';
        hint.textContent = '← → 翻段';
        nav.appendChild(hint);
      }
    }
    doc.addEventListener('keydown', event => {
      const href = decide(event, Object.assign({prevHref, nextHref}, contextFrom(doc, event.target)));
      if (!href) return;
      event.preventDefault();
      doc.defaultView.location.assign(href);
    });
    return {prevHref, nextHref};
  }

  const api = Object.freeze({decide, hrefFor, contextFrom, start});
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else if (typeof document !== 'undefined') {
    const ready = () => { start(document); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready, {once: true});
    else ready();
  }
})();
