(() => {
  const open = document.querySelector('[data-picture-open]');
  if (!open) return;
  const panel = document.getElementById('cn-picture');
  const url = panel.querySelector('[data-picture-url]');
  const add = panel.querySelector('[data-picture-add]');
  const cancel = panel.querySelector('[data-picture-cancel]');
  const remove = panel.querySelector('[data-picture-remove]');
  const status = panel.querySelector('[role=status]');
  const body = open.form.elements.body;
  const initial = status.textContent;
  let loading, inserted;

  function close() {
    if (loading) loading.src = '';
    loading = null;
    inserted = null;
    add.hidden = false;
    remove.hidden = true;
    add.disabled = url.disabled = false;
    add.textContent = '加载并插入';
    cancel.textContent = '不添加';
    status.textContent = initial;
    url.value = '';
    panel.hidden = true;
    open.setAttribute('aria-expanded', 'false');
    open.focus();
  }

  open.hidden = false;
  open.addEventListener('click', () => {
    if (!panel.hidden) return close();
    panel.hidden = false;
    open.setAttribute('aria-expanded', 'true');
    url.focus();
  });
  cancel.addEventListener('click', close);
  url.addEventListener('keydown', event => {
    if (event.key === 'Enter') {
      event.preventDefault();
      add.click();
    }
  });
  add.addEventListener('click', () => {
    let link;
    try {
      link = new URL(url.value.trim());
      if (link.protocol !== 'https:' || link.username || link.password) throw new Error();
    } catch {
      status.textContent = '请填写有效的 HTTPS 图片链接。';
      url.focus();
      return;
    }
    const image = new Image();
    loading = image;
    image.referrerPolicy = 'no-referrer';
    status.textContent = '正在加载图片…';
    url.disabled = add.disabled = true;
    image.onerror = () => {
      if (image !== loading) return;
      loading = null;
      url.disabled = add.disabled = false;
      add.textContent = '重试';
      status.textContent = '图片加载失败，正文未改动。';
    };
    image.onload = () => {
      if (image !== loading) return;
      loading = null;
      const markup = '![图片](' + link.href.replaceAll('(', '%28').replaceAll(')', '%29') + ')';
      if (body.value.length + markup.length > body.maxLength) {
        status.textContent = '添加链接后正文过长，请先缩短正文。';
        url.disabled = add.disabled = false;
        return;
      }
      const start = body.selectionEnd;
      body.setRangeText(markup, start, start, 'end');
      inserted = {start, markup};
      add.hidden = true;
      remove.hidden = false;
      cancel.textContent = '完成';
      status.textContent = '图片链接已写入正文。';
    };
    image.src = link.href;
  });
  remove.addEventListener('click', () => {
    const {start, markup} = inserted;
    if (body.value.slice(start, start + markup.length) !== markup) {
      status.textContent = '正文已修改，请在正文中删除图片链接。';
      return;
    }
    body.setRangeText('', start, start + markup.length, 'end');
    close();
  });
  open.form.addEventListener('submit', event => {
    if (loading || (!panel.hidden && !inserted && url.value.trim())) {
      event.preventDefault();
      status.textContent = '请先完成图片插入，或选择“不添加”。';
      panel.scrollIntoView({block: 'center'});
    }
  });
})();
