(() => {
  const {base, $, page, api, key, status, warn} = window.SpaceSession;
  const log = $('[data-log]'), list = $('[data-conversation]'), form = $('[data-chat]');
  const text = form.elements.body, file = form.elements.image, older = $('[data-older]');
  const bottom = $('[data-bottom]'), quote = $('[data-quote]');
  const path = '/chat/messages';
  const nodes = new Map();
  let sending = false, busy = false, again = false, timer, read = 0, reply = null, attempt;
  let stamp = '', latest = 0;
  async function acknowledge() {
    if (latest > read && pinned() && !document.hidden) {
      await api(path,{action:'read',through:latest});
      read = latest;
    }
  }
  let target = Number(location.hash.match(/^#message-(\d+)$/)?.[1]);
  const pinned = () => log.scrollHeight - log.scrollTop - log.clientHeight < 60;

  function el(parent, tag, value) {
    const node = document.createElement(tag);
    if (value) node.textContent = value;
    parent.append(node);
    return node;
  }
  function choose(row) {
    reply = row;
    quote.hidden = !row;
    quote.querySelector('span').textContent = row ? row.name+' · '+(row.body.slice(0,100) || '[图片]') : '';
    if (row) text.focus();
  }
  function bubble(row) {
    const li = document.createElement('li');
    li.classList.toggle('mine', row.mine);
    li.id = 'message-'+row.id;
    const name = el(li,'small',row.name+(row.handle ? ' · @'+row.handle : '')+'　'+row.when);
    const replyButton = el(name,'button','引用');
    replyButton.type = 'button';
    replyButton.onclick = () => choose(row);
    const content = el(li,'div');
    if (row.quote) el(content,'blockquote',row.quote);
    if (row.body) {
      const message = el(content,'span',row.body);
      window.renderArchiveProblemMath?.(message);
    }
    if (row.image) {
      const link = el(content,'a');
      link.href = base+path+'/'+row.id+'/image';
      link.target = '_blank';
      link.rel = 'noopener';
      const image = el(link,'img');
      image.alt = '群聊图片';
      image.src = link.href;
      image.onload = () => { if (bottom.hidden && li === list.lastElementChild) log.scrollTop = log.scrollHeight; };
    }
    return li;
  }

  async function refresh(previous=false, force=false) {
    if (busy) { again = true; return; }
    clearTimeout(timer);
    busy = true;
    try {
      if (page.hidden || document.hidden) return;
      const first = list.firstElementChild?.id.split('-')[1];
      const packet = await api(path+(previous && first ? '?before='+first : '?known='+stamp));
      if (packet.unchanged) {
        await acknowledge();
        status('实时接收中');
        return;
      }
      const {messages,more} = packet;
      if (!previous) {
        // A visibility change or a long disconnect may leave holes in a loaded window.
        const low = messages[0]?.id || 0;
        const active = new Set(messages.map(row=>row.id));
        if (first && (!active.has(latest) || [...nodes.keys()].some(id => id>=low && !active.has(id)))) {
          list.replaceChildren();
          nodes.clear();
          older.hidden = !more;
        }
        latest = messages.at(-1)?.id || 0;
        stamp = packet.stamp;
      }
      const oldHeight = log.scrollHeight;
      const follow = force || !nodes.size || pinned();
      const frag = document.createDocumentFragment();
      let fresh = 0;
      for (const row of messages) {
        if (nodes.has(row.id)) continue;
        const node = bubble(row);
        nodes.set(row.id,node);
        frag.append(node);
        fresh++;
      }
      if (!first || previous) older.hidden = !more;
      if (previous) {
        list.prepend(frag);
        log.scrollTop += log.scrollHeight - oldHeight;
      } else {
        list.append(frag);
        if (follow) log.scrollTop = log.scrollHeight;
        else if (fresh) bottom.hidden = false;
        if (follow) await acknowledge();
      }
      if (target && !previous && !nodes.has(target) && latest > target) {
        const old = await api(path+'?before='+(target+1));
        const row = old.messages.find(m=>m.id === target);
        if (row) {
          const notice = document.createElement('ol');
          const pinnedMessage = bubble(row);
          pinnedMessage.id = 'quoted-target';
          notice.append(pinnedMessage);
          log.prepend(notice);
          pinnedMessage.classList.add('rt-target');
          log.scrollTop = 0;
        }
        target = null;
      }
      if (target && nodes.has(target)) {
        nodes.get(target).scrollIntoView({block:'center'});
        nodes.get(target).classList.add('rt-target');
        target = null;
      }
      $('[data-empty]').hidden = nodes.size > 0;
      status('实时接收中');
    } catch {
      status('连接中断，正在重试');
    } finally {
      busy = false;
      const catchUp = again;
      again = false;
      timer = setTimeout(() => refresh(false,catchUp), catchUp ? 50 : 1300);
    }
  }
  older.onclick = () => refresh(true);
  bottom.onclick = () => { log.scrollTop = log.scrollHeight; bottom.hidden = true; };
  log.onscroll = () => { if (pinned()) bottom.hidden = true; };
  quote.querySelector('button').onclick = () => choose(null);
  file.onchange = () => {
    $('[data-clear]').hidden = !file.files.length;
    $('[data-image-label]').textContent = file.files[0]?.name || '图片最多 2 MB';
  };
  $('[data-clear]').onclick = () => { file.value = ''; file.onchange(); };
  form.onsubmit = async e => {
    e.preventDefault();
    if (sending) return;
    const image = file.files[0];
    if (!text.value.trim() && !image) return warn('请先输入消息或选择图片。');
    const data = new FormData(form);
    if (!image) data.delete('image');
    if (reply) data.set('reply',reply.id);
    if (!attempt || attempt.text !== text.value || attempt.image !== image || attempt.reply !== reply) {
      attempt = {key:key(), text:text.value, image, reply};
    }
    data.set('key',attempt.key);
    sending = true;
    form.inert = true;
    try {
      warn('');
      await api(path,data);
      form.reset();
      choose(null);
      file.onchange();
      attempt = null;
      await refresh(false,true);
    } catch (e) { warn(e.status ? e.message : '未确认发送结果，原文已保留，可重试。'); }
    finally { sending = false; form.inert = false; text.focus(); }
  };
  text.onkeydown = e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !e.isComposing) form.requestSubmit();
  };
  window.addEventListener('online', () => refresh());
  refresh();
})();
