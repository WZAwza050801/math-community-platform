(() => {
  const {base, $, root, page, api, key, status, warn, save, actor} = window.SpaceSession;
  const {EditorState, EditorView, history, keymap, historyKeymap, defaultKeymap, markdown, collab,
    ChangeSet, receiveUpdates, sendableUpdates, getSyncedVersion, StateField, StateEffect,
    Decoration, WidgetType, undo, redo} = window.CommunityCodeMirror;
  const path = '/document/state';
  const client = key(), clientID = actor + ':' + client;
  const publish = $('[data-publish]'), conflict = $('[data-conflict]'), merged = conflict.querySelector('input');
  let view, info, busy = false, timer, scheduled = false, rendering, renderSeq = 0, blocked = false, missingAck = false;
  const pending = () => view ? sendableUpdates(view.state) : [];
  const version = () => getSyncedVersion(view.state);
  const cursorEffect = StateEffect.define();
  class Cursor extends WidgetType {
    constructor(handle) { super(); this.handle = handle; }
    eq(other) { return other.handle === this.handle; }
    toDOM() {
      const marker = document.createElement('span');
      marker.className = 'rt-caret';
      const colors = ['#b25126','#176b61','#5549bd','#2c5fa8'];
      const index = [...this.handle].reduce((sum,c) => sum+c.charCodeAt(0),0);
      marker.style.setProperty('--caret', colors[index % colors.length]);
      marker.title = '@'+this.handle;
      marker.dataset.person = this.handle;
      return marker;
    }
  }
  const carets = StateField.define({
    create: () => Decoration.none,
    update(value, tr) {
      for (const effect of tr.effects) if (effect.is(cursorEffect)) return effect.value;
      return value.map(tr.changes);
    },
    provide: field => EditorView.decorations.from(field)
  });
  function displayPeers(peers) {
    $('[data-peers]').textContent = peers.length ? '同屏 · '+peers.map(p=>'@'+p.handle).join('、') : '当前只有你在编辑';
    const marks = [];
    for (const p of peers) {
      if (p.version !== version()) continue;
      let pos = p.cursor;
      for (const edit of pending()) pos = edit.changes.mapPos(Math.min(pos,edit.changes.length));
      const widget = Decoration.widget({widget:new Cursor(p.handle), side:1});
      marks.push(widget.range(Math.min(pos,view.state.doc.length)));
    }
    view.dispatch({effects:cursorEffect.of(Decoration.set(marks,true))});
  }
  function preview() {
    const id = ++renderSeq;
    clearTimeout(rendering);
    const body = view.state.doc.toString();
    $('[data-length]').textContent = Array.from(body).length+' / 16000 字';
    if (!body.trim()) {
      $('[data-rendered]').textContent = '输入 Markdown 或 LaTeX 公式后，在这里查看排版。';
      return;
    }
    rendering = setTimeout(async () => {
      const box = $('[data-rendered]');
      try {
        const {html} = await api('/note/preview',{body});
        if (id !== renderSeq) return;
        // Same server-side sanitized Markdown rendering as the shared notebook.
        box.innerHTML = html;
        window.renderCommunityMath?.(box);
      } catch { if (id === renderSeq) box.textContent = '预览暂不可用，编辑内容仍保留。'; }
    },400);
  }
  function reflect(data) {
    if (info?.revision !== data.revision || info?.version !== data.version) merged.checked = false;
    info = data;
    conflict.hidden = data.revision === data.base;
    if (!conflict.hidden) {
      conflict.querySelector('pre').textContent = data.published;
      if (!merged.checked) conflict.open = true;
    }
    if (!pending().length && version() === data.version) {
      $('[data-saved]').textContent = data.matches && data.revision ? '已发布为第 '+data.revision+' 版共享笔记' :
        (data.revision ? '共享笔记 · 第 '+data.revision+' 版' : '尚未发布');
    }
    controls();
  }
  function controls() {
    publish.disabled = !view || blocked || missingAck || info?.matches || !view.state.doc.toString().trim() || pending().length > 0 ||
      version() !== info?.version || (!conflict.hidden && !merged.checked);
  }
  function schedule(delay) {
    clearTimeout(timer);
    if (!blocked) timer = setTimeout(sync,delay);
  }
  function expedite() {
    if (scheduled || busy) return;
    scheduled = true;
    schedule(130);
  }
  function create(data) {
    view = new EditorView({
      parent:$('[data-editor]'),
      state:EditorState.create({doc:data.body, extensions:[
        window.CommunityCodeMirror.intelligence(),
        history(), keymap.of([...defaultKeymap,...historyKeymap]), markdown(), EditorView.lineWrapping,
        collab({startVersion:data.version,clientID}), carets,
        EditorView.contentAttributes.of({'aria-label':'实时文档正文',spellcheck:'false'}),
        EditorView.updateListener.of(update => {
          if (update.docChanged) {
            merged.checked = false;
            $('[data-saved]').textContent = '';
            preview();
            controls();
            if (pending().length) {
              status('同步中…');
              expedite();
            }
          } else if (update.selectionSet) expedite();
        })
      ]})
    });
    $('[data-backup]').disabled = false;
    reflect(data);
    preview();
    const pin = new URLSearchParams(location.search).get('board');
    if (pin && /^[1-9][0-9]{0,17}$/.test(pin)) {
      const link = '[白板 · 第 '+pin+' 步]('+location.origin+base+'/board/history?at='+pin+')';
      if (confirm('在实时文档末尾插入该白板版本的链接？')) {
        view.dispatch({changes:{from:view.state.doc.length, insert:'\n\n'+link}});
      }
      window.history.replaceState(null,'',base+'/document');
    }
  }
  async function sync() {
    scheduled = false;
    if (busy || blocked) return;
    busy = true;
    let delay = 850;
    try {
      if (page.hidden || document.hidden) return;
      if (!view) create(await api(path));
      if (view.composing) { delay = 240; return; }
      const request = {client, version:version(), base:info.base, cursor:view.state.selection.main.head,
        changes:pending().slice(0,64).map(u => u.changes.toJSON())};
      const data = await api(path,request);
      if (view.composing) { delay = 240; return; }
      if (data.updates.length) {
        const updates = data.updates.map(u=>({...u,changes:ChangeSet.fromJSON(u.changes)}));
        view.dispatch(receiveUpdates(view.state, updates));
      }
      if (missingAck) {
        warn('');
        preview();
      }
      missingAck = false;
      reflect(data);
      displayPeers(data.peers);
      const behind = pending().length || version() < data.version;
      status(behind ? '同步中…' : '已同步 · 第 '+version()+' 次编辑');
      if (behind) delay = 45;
    } catch (e) {
      missingAck = true;
      if (e.status && [403,409,422].includes(e.status)) {
        blocked = true;
        warn(e.message);
        status('同步暂停，请下载副本');
      } else {
        status('网络中断，保留本页将自动重试');
        delay = 1700;
      }
    } finally { busy = false; controls(); schedule(delay); }
  }
  merged.onchange = controls;
  publish.onclick = async () => {
    if (publish.disabled || view.composing) return;
    clearTimeout(timer);
    if (busy) {
      const requested = info;
      setTimeout(() => {
        if (requested.version === info.version && requested.revision === info.revision) publish.click();
      },150);
      return;
    }
    busy = true;
    publish.disabled = true;
    try {
      const data = await api(path,{action:'publish',version:version(), revision:info.revision,
        merged:!conflict.hidden && merged.checked});
      info.revision = info.base = data.revision;
      info.matches = true;
      conflict.hidden = true;
      merged.checked = false;
      warn('');
      $('[data-saved]').textContent = '已发布为第 '+data.revision+' 版共享笔记';
    } catch (e) { warn(e.message); }
    finally { busy = false; schedule(80); }
  };
  function insert(start, end='', content) {
    if (!view) return;
    const {from,to} = view.state.selection.main;
    const selected = content ?? view.state.sliceDoc(from,to);
    const value = start+selected+end;
    if (Array.from(view.state.doc.toString().slice(0,from)+value+view.state.doc.toString().slice(to)).length > 16000) {
      warn('插入后会超过 16000 字，请先精简正文。');
      return;
    }
    view.dispatch({changes:{from,to,insert:value},selection:{anchor:from+start.length+selected.length},scrollIntoView:true});
    view.focus();
  }
  root.querySelectorAll('[data-insert]').forEach(button => button.onclick = () => {
    insert(...button.dataset.insert.split('|'));
  });
  const links = $('[data-link-form]');
  const {caption, address} = links.elements;
  for (const button of root.querySelectorAll('[data-link]')) {
    button.onclick = () => {
      if (!view) return;
      const image = button.dataset.link === 'image';
      const {from,to} = view.state.selection.main;
      links.hidden = false;
      links.dataset.kind = button.dataset.link;
      $('[data-link-label]').textContent = image ? '图片说明' : '链接文字';
      $('[data-image-note]').hidden = !image;
      caption.value = view.state.sliceDoc(from,to).slice(0,160);
      address.value = '';
      address.setCustomValidity('');
      (caption.value ? address : caption).focus();
    };
  }
  address.oninput = () => address.setCustomValidity('');
  links.onsubmit = event => {
    event.preventDefault();
    if (!/^https?:\/\//i.test(address.value)) {
      address.setCustomValidity('请输入完整的 http 或 https 网址。');
      address.reportValidity();
      return;
    }
    const name = caption.value.replace(/[\[\]\\]/g, '\\$&');
    const href = new URL(address.value).href.replaceAll('(', '%28').replaceAll(')', '%29');
    insert(links.dataset.kind === 'image' ? '![' : '[', ']('+href+')', name);
    links.hidden = true;
  };
  $('[data-cancel]').onclick = () => { links.hidden = true; view?.focus(); };
  const expand = $('[data-expand]');
  expand.onclick = () => {
    const expanded = expand.closest('.sd-compose').classList.toggle('sn-expanded');
    expand.setAttribute('aria-pressed',String(expanded));
    expand.textContent = expanded ? '返回编辑' : '独立预览 ↗';
    if (!expanded) view?.requestMeasure();
  };
  $('[data-undo]').onclick = () => view && undo(view);
  $('[data-redo]').onclick = () => view && redo(view);
  $('[data-backup]').onclick = () => {
    if (view) save(new Blob([view.state.doc.toString()],{type:'text/markdown;charset=utf-8'}),'Mathesis-document.md');
  };
  window.addEventListener('beforeunload', e => {
    if (!page.hidden && pending().length) { e.preventDefault(); e.returnValue = ''; }
  });
  window.addEventListener('online', () => schedule(0));
  sync();
})();
