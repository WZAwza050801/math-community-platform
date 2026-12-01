(() => {
  document.querySelectorAll('[data-floor-link]').forEach(link => {
    let url;
    try {
      url = new URL(link.getAttribute('href'), location.href);
      if (url.origin !== location.origin) return;
    } catch (_) { return; }
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'floor-copy';
    button.textContent = '复制楼层链接';
    const status = document.createElement('span');
    status.className = 'floor-copy-status';
    status.setAttribute('role', 'status');
    const fallback = document.createElement('input');
    fallback.type = 'text';
    fallback.className = 'floor-copy-fallback';
    fallback.readOnly = true;
    fallback.hidden = true;
    fallback.setAttribute('aria-label', '楼层链接，选择后手动复制');
    fallback.value = url.href;
    link.after(button, status, fallback);
    button.addEventListener('click', async () => {
      try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error('clipboard unavailable');
        await navigator.clipboard.writeText(url.href);
        fallback.hidden = true;
        status.textContent = '已复制。';
      } catch (_) {
        fallback.hidden = false;
        status.textContent = '请手动复制链接：';
        fallback.focus();
        fallback.select();
      }
    });
  });
})();
