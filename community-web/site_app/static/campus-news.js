(() => {
  const archive = document.querySelector('.cn-archive');
  if (!archive) return;
  document.addEventListener('click', event => {
    if (!archive.contains(event.target)) archive.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && archive.open) {
      archive.open = false;
      archive.querySelector('summary').focus();
    }
  });

  const more = document.querySelector('[data-news-more]');
  if (!more) return;
  const rows = document.querySelector('[data-news-rows]');
  const status = document.querySelector('[data-news-status]');
  const owner = doc => doc.querySelector('[data-research-owner]')?.dataset.researchOwner;
  async function append(event) {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (more.hasAttribute('aria-busy')) return;
    more.setAttribute('aria-busy', 'true');
    status.textContent = '正在加载…';
    try {
      const result = await fetch(more.href, {cache: 'no-store', credentials: 'same-origin', redirect: 'error'});
      if (!result.ok) throw new Error();
      const page = new DOMParser().parseFromString(await result.text(), 'text/html');
      const batch = page.querySelector('[data-news-rows]');
      if (!batch || !owner(document) || owner(page) !== owner(document)) throw new Error();
      const count = batch.childElementCount;
      const first = batch.querySelector('.cn-title');
      const next = page.querySelector('[data-news-more]');
      rows.append(...batch.children);
      if (next) more.href = next.href;
      else more.remove();
      status.textContent = (count ? '已加载 ' + count + ' 条。' : '本页暂无公开新闻。') +
        (next ? '' : '已到末尾。');
      first?.focus({preventScroll: true});
    } catch {
      status.textContent = '未能加载，请点击链接直接打开下一页。';
      more.removeEventListener('click', append);
      more.textContent = '打开下一页';
    } finally {
      more.removeAttribute('aria-busy');
    }
  }
  more.addEventListener('click', append);
})();
