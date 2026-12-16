(() => {
  'use strict';

  function normalize(value) {
    return String(value || '').trim().toLowerCase();
  }

  function rowKind(row) {
    return row && row.dataset ? String(row.dataset.profileKind || '') : '';
  }

  function rowMatches(row, filter, query) {
    if (filter && filter !== 'all' && rowKind(row) !== filter) return false;
    const needle = normalize(query);
    if (!needle) return true;
    return normalize(row && row.textContent).indexOf(needle) !== -1;
  }

  function wire(filters, doc) {
    const list = doc.querySelector('[data-profile-list]');
    if (!list) return null;
    const rows = Array.from(list.querySelectorAll('[data-profile-kind]'));
    if (!rows.length) return null;
    const buttons = Array.from(filters.querySelectorAll('[data-profile-filter]'));
    const search = filters.querySelector('[data-profile-search]');
    const noMatch = doc.querySelector('[data-profile-no-match]');
    const status = doc.querySelector('[data-profile-filter-status]');
    let active = 'all';
    if (buttons.length && !buttons.some(button => button.dataset.profileFilter === active)) {
      active = String(buttons[0].dataset.profileFilter || 'all');
    }

    function apply() {
      const query = normalize(search && search.value);
      let shown = 0;
      rows.forEach(row => {
        const hit = rowMatches(row, active, query);
        row.hidden = !hit;
        if (hit) shown += 1;
      });
      const filtered = active !== 'all' || Boolean(query);
      if (noMatch) {
        noMatch.hidden = !(filtered && shown === 0);
        noMatch.textContent = query ? '没有匹配的内容。' : '当前页没有这类公开贡献。';
      }
      if (status) {
        status.textContent = filtered && shown > 0 ? '显示 ' + shown + ' 条' : '';
      }
    }

    buttons.forEach(button => {
      button.addEventListener('click', () => {
        active = String(button.dataset.profileFilter || 'all');
        buttons.forEach(item => item.setAttribute('aria-pressed', item === button ? 'true' : 'false'));
        apply();
      });
    });
    if (search) {
      search.addEventListener('input', apply);
      search.addEventListener('keydown', event => {
        if (event.key === 'Escape' && search.value) {
          search.value = '';
          apply();
        }
      });
    }
    apply();
    return { apply };
  }

  function start(doc) {
    if (!doc || typeof doc.querySelectorAll !== 'function') return 0;
    const run = () => {
      let wired = 0;
      Array.from(doc.querySelectorAll('[data-profile-filters]') || []).forEach(filters => {
        if (wire(filters, doc)) {
          filters.hidden = false;
          wired += 1;
        }
      });
      return wired;
    };
    if (doc.readyState === 'loading') {
      doc.addEventListener('DOMContentLoaded', run, { once: true });
      return 0;
    }
    return run();
  }

  const api = Object.freeze({ rowMatches, start });
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else if (typeof document !== 'undefined') {
    start(document);
  }
})();
