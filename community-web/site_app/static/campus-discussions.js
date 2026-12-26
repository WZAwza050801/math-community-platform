(() => {
  const root = document.querySelector('.ct');
  if (!root) return;

  for (const control of root.querySelectorAll('#ct-size, [data-ct-submit]')) {
    control.addEventListener('change', () => control.form.requestSubmit());
  }

  // Keep inline notation readable. Tap or tab to a rendered formula for source and copy controls.
  document.addEventListener('DOMContentLoaded', () => {
    for (const formula of root.querySelectorAll('.formula-inline')) {
      if (!formula.querySelector('.katex')) continue;
      formula.tabIndex = 0;
      formula.title = '点击或聚焦显示公式操作';
      formula.addEventListener('click', event => {
        if (!event.target.closest('button, code')) formula.focus();
      });
    }
  });

  const now = Date.now();
  for (const time of root.querySelectorAll('time[datetime]')) {
    const date = new Date(time.dateTime);
    const minutes = Math.floor((now - date) / 60000);
    if (!Number.isFinite(minutes) || minutes < 0) continue;
    time.title = date.toLocaleString('zh-CN');
    time.textContent = minutes < 1 ? '刚刚' : minutes < 60 ? minutes + ' 分钟前' :
      minutes < 1440 ? Math.floor(minutes / 60) + ' 小时前' :
      date.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' });
  }

  if (matchMedia('(max-width: 900px)').matches) {
    for (const info of root.querySelectorAll('.thread-info')) info.open = false;
  }

  for (const button of root.querySelectorAll('[data-ct-copy]')) {
    const link = button.closest('.ct-row').querySelector('.ct-title');
    const status = button.nextElementSibling;
    button.hidden = false;
    let timer;
    button.addEventListener('click', async () => {
      clearTimeout(timer);
      try {
        await navigator.clipboard.writeText(link.href);
        status.textContent = '已复制';
        timer = setTimeout(() => { status.textContent = ''; }, 2500);
      } catch {
        const input = document.createElement('input');
        input.readOnly = true;
        input.setAttribute('aria-label', '讨论链接，选择后手动复制');
        input.value = link.href;
        status.replaceChildren(input);
        input.focus();
        input.select();
        input.addEventListener('blur', () => status.replaceChildren());
      }
    });
  }

  document.addEventListener('click', event => {
    for (const menu of root.querySelectorAll('.ct-menu[open]')) {
      if (!menu.contains(event.target)) menu.open = false;
    }
  });
  root.addEventListener('keydown', event => {
    const menu = event.target.closest('.ct-menu[open], .ct-operations[open]');
    if (event.key === 'Escape' && menu) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
})();
