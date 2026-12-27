(() => {
  const page = document.querySelector('[data-private-owner].ib');
  const status = page?.querySelector('[data-live-status]');
  if (!status) return;
  const owner = page.dataset.privateOwner;
  let stamp = '', controller, timer, sending = false;
  const hint = '实时接收中';
  const options = {cache: 'no-store', credentials: 'same-origin'};
  function render(root) {
    for (const text of root.querySelectorAll('[data-dm-text]')) {
      text.dataset.source = text.textContent;
      if (text.textContent.includes('$') && window.katex) {
        text.textContent.split(/(\$[^$\n]{1,800}\$)/g).forEach((part, i) => {
          if (!i) text.textContent = '';
          if (i % 2 === 0) return text.append(part);
          const node = document.createElement('span');
          try {
            window.katex.render(part.slice(1,-1), node, {trust:false, maxExpand:250, maxSize:12});
            text.append(node);
          } catch { text.append(part); }
        });
      }
    }
    for (const quote of root.querySelectorAll('[data-quote]')) quote.hidden = false;
  }
  render(page);
  page.addEventListener('click', event => {
    const quote = event.target.closest('[data-quote]');
    const field = page.querySelector('#dm-body');
    if (!quote || !field) return;
    const source = quote.parentElement.querySelector('[data-dm-text]').dataset.source;
    const prefix = '> ' + source.slice(0,240).replace(/\n/g,'\n> ') + '\n';
    if (prefix.length + field.value.length <= field.maxLength) {
      field.setRangeText(prefix, 0, 0, 'end');
      field.focus();
    }
  });

  function stop() {
    clearTimeout(timer);
    controller?.abort();
  }
  function invalidate() {
    stop();
    page.hidden = true;
    location.reload();
  }
  async function merge(response) {
    if (response.status === 401 || response.url.includes('/login?')) return invalidate();
    const next = new DOMParser().parseFromString(await response.text(), 'text/html');
    const fresh = next.querySelector('.ib[data-private-owner]');
    if (!fresh || fresh.dataset.privateOwner !== owner) {
      if (response.ok) return invalidate();
      throw new Error('同步未完成');
    }
    if (!response.ok) throw new Error(fresh.querySelector('.ib-error')?.textContent || '消息未发送');
    const list = page.querySelector('#dm-list');
    list.replaceChildren(...fresh.querySelector('#dm-list').childNodes);
    page.querySelector('[data-search]')?.dispatchEvent(new Event('input'));
    const old = page.querySelector('.ib-chat');
    const chat = fresh.querySelector('.ib-chat');
    if (!old || !chat) return;
    const log = old.querySelector('ol');
    const nearEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
    const offset = log.scrollTop;
    const activeForm = old.querySelector('#dm-compose');
    const nextForm = chat.querySelector('#dm-compose');
    const preserve = activeForm && nextForm && page.dataset.dmConversation === fresh.dataset.dmConversation;
    if (preserve) {
      activeForm.querySelector('small').textContent = nextForm.querySelector('small').textContent;
      nextForm.remove();
    }
    if (page.dataset.dmConversation === fresh.dataset.dmConversation && old.querySelector('.ib-options[open]')) {
      chat.querySelector('.ib-options').replaceWith(old.querySelector('.ib-options'));
    }
    render(chat);
    if (preserve) {
      for (const node of [...old.children]) if (node !== activeForm) node.remove();
      activeForm.before(...chat.children);
    } else {
      old.replaceChildren(...chat.children);
    }
    page.dataset.dmConversation = fresh.dataset.dmConversation;
    old.querySelector('ol').scrollTop = nearEnd ? old.querySelector('ol').scrollHeight : offset;
    for (const badge of document.querySelectorAll('[data-dm-badge]')) {
      const count = next.querySelector('[data-dm-badge]')?.textContent || '0';
      badge.textContent = count;
      badge.hidden = count === '0';
    }
  }
  async function sync() {
    stop();
    if (document.hidden || sending) return;
    if (page.hidden) { timer = setTimeout(sync, 700); return; }
    const request = new AbortController();
    controller = request;
    const opts = {...options, signal: request.signal};
    let delay = 100;
    try {
      const r = await fetch('/api/v1/me/messages/live?since=' + stamp,
        {...opts, headers:{'X-Mathesis-Owner':owner}});
      if ([401,403].includes(r.status)) return invalidate();
      if (!r.ok) throw new Error();
      const update = await r.json();
      if (request.signal.aborted || document.hidden || page.hidden) return;
      if (update.changed) {
        // A list preview never marks a conversation read. Only refresh the page actually open.
        const fresh = await fetch(location.pathname + location.search, opts);
        if (request.signal.aborted || document.hidden || page.hidden) return;
        await merge(fresh);
        stamp = update.revision;
      }
      status.textContent = hint;
    } catch (error) {
      if (request.signal.aborted) return;
      delay = 3500;
      status.textContent = '连接中断，正在重连…';
    } finally {
      if (!request.signal.aborted) timer = setTimeout(sync, delay);
    }
  }
  page.addEventListener('submit', async event => {
    const form = event.target;
    if (form.id !== 'dm-compose') return;
    event.preventDefault();
    if (sending || page.hidden) return;
    const field = form.querySelector('textarea');
    if (!field.value.trim() && !form.elements.image.files.length) return;
    stop();
    sending = true;
    const button = form.querySelector('button[type=submit]');
    button.disabled = true;
    field.readOnly = true;
    const data = new FormData(form);
    form.elements.image.disabled = true;
    page.querySelector('.ib-error')?.remove();
    try {
      const reply = await fetch(form.action, {...options,method:'POST',body:data});
      await merge(reply);
      form.reset();
      const log = page.querySelector('.ib-chat ol');
      log.scrollTop = log.scrollHeight;
    } catch (error) {
      const p = document.createElement('p');
      p.className = 'ib-error';
      p.setAttribute('role','alert');
      p.textContent = error.message.includes('未发送') ? error.message : '发送状态未确认，请先查看消息记录。';
      status.closest('header').after(p);
    } finally {
      button.disabled = false;
      field.readOnly = false;
      form.elements.image.disabled = false;
      sending = false;
      void sync();
    }
  });
  window.addEventListener('pagehide', stop);
  window.addEventListener('pageshow', sync);
  window.addEventListener('online', sync);
  document.addEventListener('visibilitychange', sync);
})();
