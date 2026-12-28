(() => {
  const page = document.querySelector('.ib');
  if (!page) return;
  for (const input of page.querySelectorAll('[data-push-toggle]')) input.disabled = false;
  if (location.hash === '#dm-compose') page.dataset.privateInitialAnchor = 'dm-compose';
  const log = page.querySelector('.ib-chat ol');
  if (log && window.ResizeObserver) {
    const observer = new ResizeObserver(() => {
      if (!log.clientHeight) return;
      log.scrollTop = log.scrollHeight;
      observer.disconnect();
    });
    observer.observe(log);
  }
  const search = page.querySelector('[data-search]');
  if (!search) return;
  page.querySelector('[data-search-label]').hidden = false;
  const normalize = text => text.normalize('NFKC').toLowerCase();
  function filter() {
    const rows = [...page.querySelectorAll('[data-peer]')];
    const term = normalize(search.value.trim());
    for (const row of rows) {
      const identity = row.querySelector('[data-peer-name]') || row;
      row.hidden = !normalize(identity.textContent + ' @' + row.dataset.peer).includes(term);
    }
    page.querySelector('[data-no-match]').hidden = !term || rows.some(row => !row.hidden);
  }
  search.addEventListener('input', filter);
  filter();
})();
