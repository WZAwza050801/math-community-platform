(() => {
  // The archive appends server-rendered rows, so bind once for all pages.
  function message(bar, text) {
    bar.querySelector('.cn-result').textContent = text;
  }

  document.addEventListener('submit', async event => {
    const form = event.target.closest('form[data-news-action]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button');
    if (button.disabled) return;
    const bar = form.closest('.cn-tools');
    const topic = bar.dataset.newsTopic;
    const like = form.dataset.newsAction === 'like';
    const desired = button.getAttribute('aria-pressed') !== 'true';
    const csrf = form.elements.namedItem(like ? 'likeCsrf' : 'csrf').value;
    const url = like ? '/api/v1/discussions/' + topic + '/posts/1/like' : '/api/v1/me/bookmarks/' + topic;
    button.disabled = true;
    message(bar, '');
    try {
      const response = await fetch(url, {
        method: like ? 'POST' : desired ? 'PUT' : 'DELETE',
        headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
        credentials: 'same-origin', redirect: 'error', cache: 'no-store',
        body: like ? JSON.stringify({desired}) : desired ? '{}' : undefined
      });
      const data = await response.json();
      if (!response.ok) {
        message(bar, data.error?.message || '操作失败，请刷新后重试。');
        return;
      }
      const active = like ? data.liked : data.saved;
      if (typeof active !== 'boolean') throw new Error();
      button.setAttribute('aria-pressed', String(active));
      button.querySelector('span').textContent = like ? (active ? '已赞' : '点赞') : (active ? '已收藏' : '收藏');
      if (like) {
        button.querySelector('b').textContent = data.likeCount;
        form.elements.desired.value = active ? '0' : '1';
      } else {
        form.elements.namedItem('action').value = active ? 'remove' : 'save';
        message(bar, active ? '已加入我的收藏' : '已取消收藏');
      }
    } catch {
      message(bar, '未能确认操作结果，请刷新后查看。');
    } finally {
      button.disabled = false;
    }
  });

  document.addEventListener('toggle', event => {
    const menu = event.target;
    if (!menu.matches('.cn-share') || !menu.open) return;
    menu.querySelector('[data-news-native]').hidden = !navigator.share;
  }, true);

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const menu = document.querySelector('.cn-share[open]');
    if (menu) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });

  document.addEventListener('click', async event => {
    for (const open of document.querySelectorAll('.cn-share[open]')) {
      if (!open.contains(event.target)) open.open = false;
    }
    const choice = event.target.closest('[data-news-copy],[data-news-native]');
    if (!choice) return;
    event.preventDefault();
    const menu = choice.closest('.cn-share');
    const bar = menu.closest('.cn-tools');
    const url = menu.querySelector('[data-news-copy]').href;
    menu.open = false;
    menu.querySelector('summary').focus();
    try {
      if (choice.hasAttribute('data-news-native')) {
        await navigator.share({url});
      } else {
        await navigator.clipboard.writeText(url);
        message(bar, '新闻链接已复制');
      }
    } catch (error) {
      if (error.name !== 'AbortError') message(bar, '请手动复制链接：' + url);
    }
  });

  window.addEventListener('pageshow', event => {
    if (event.persisted) location.reload();
  });
})();
