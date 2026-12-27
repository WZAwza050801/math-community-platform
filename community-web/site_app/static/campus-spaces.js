(() => {
  const room = document.querySelector('[data-room], [data-roster]');
  if (!room) {
    const picker = document.querySelector('#new-space select[name=uid]');
    if (picker) {
      const question = document.querySelector('[data-space-question]');
      const update = () => {
        question.hidden = !picker.value;
        question.textContent = picker.selectedOptions[0]?.textContent || '';
      };
      picker.addEventListener('change', update);
      update();
    }
    const search = document.querySelector('[data-space-search]');
    if (!search) return;
    const field = search.querySelector('input');
    const rows = Array.from(document.querySelectorAll('[data-space-id]'));
    const normalize = text => text.normalize('NFKC').toLowerCase().trim();
    const filter = () => {
      const query = normalize(field.value);
      for (const row of rows) {
        row.hidden = !normalize(row.firstElementChild.textContent + ' ' + row.dataset.uid).includes(query);
      }
      document.querySelector('[data-space-empty]').hidden = rows.some(row => !row.hidden);
    };
    search.hidden = false;
    field.addEventListener('input', filter);
    filter();
    return;
  }
  const page = room.closest('[data-private-owner]');
  const editor = page.querySelector('[data-note-editor], [data-record-editor]');
  const composing = editor?.hasAttribute('data-record-editor');
  const activity = room.hasAttribute('data-activity');
  if (editor) setupEditor();

  function setupEditor() {
    const pick = page.querySelector('[data-pick-mention]');
    if (pick) {
      (pick.closest('[data-mention-label]') || pick).hidden = false;
      pick.addEventListener('change', () => {
        if (!pick.value) return;
        const field = pick.form.elements.body;
        const value = ' @' + pick.value + ' ';
        if (field.value.length - (field.selectionEnd - field.selectionStart) + value.length <= field.maxLength) {
          field.setRangeText(value, field.selectionStart, field.selectionEnd, 'end');
          field.focus();
          field.dispatchEvent(new Event('input', {bubbles:true}));
        }
        pick.value = '';
      });
    }
    const kind = page.querySelector('[data-entry-kind]');
    const paper = page.querySelector('[data-entry-paper]');
    if (paper) {
      const sync = () => {
        paper.hidden = kind.value !== 'paper';
        paper.querySelector('select').required = !paper.hidden;
      };
      kind.addEventListener('change', sync);
      sync();
    }
    const tools = editor.querySelector('.rs-tools');
    const body = editor.elements.body;
    const formats = {
      bold: ['**', '加粗文字', '**'], italic: ['*', '斜体文字', '*'], heading: ['## ', '小标题', ''],
      formula: ['$$', 'x^2', '$$'], quote: ['> ', '引用文字', ''], code: ['`', '代码', '`'], link: ['[', '链接文字', '](https://)'], list: ['- ', '列表项', '']
    };
    tools.hidden = false;
    tools.addEventListener('click', event => {
      const format = formats[event.target.closest('button')?.dataset.format];
      if (!format) return;
      const start = body.selectionStart;
      const end = body.selectionEnd;
      let [prefix, example, suffix] = format;
      if (prefix === '$$') {
        if (start && body.value[start - 1] !== '\n') prefix = '\n\n' + prefix;
        if (end < body.value.length && body.value[end] !== '\n') suffix += '\n\n';
      } else if (!suffix && start && body.value[start - 1] !== '\n') {
        prefix = '\n' + prefix;
      }
      const value = body.value.slice(start, end) || example;
      if (body.value.length - (end - start) + prefix.length + value.length + suffix.length > body.maxLength) return;
      body.setRangeText(prefix + value + suffix, start, end);
      body.focus();
      body.setSelectionRange(start + prefix.length, start + prefix.length + value.length);
      body.dispatchEvent(new Event('input', {bubbles: true}));
    });
  }

  function setupPreview(form, body, csrf) {
    const panel = form.querySelector('[data-preview]');
    if (!panel) return;
    const status = form.querySelector('[data-preview-status]');
    const toggle = form.querySelector('[data-expand]');
    toggle.hidden = false;
    toggle.addEventListener('click', () => {
      const expanded = form.classList.toggle('sn-expanded');
      toggle.setAttribute('aria-pressed', String(expanded));
      toggle.textContent = expanded ? '返回编辑' : '展开预览';
    });
    body.addEventListener('invalid', () => {
      if (form.classList.contains('sn-expanded')) toggle.click();
    });
    let timer, active;
    function update() {
      clearTimeout(timer);
      active?.abort();
      const text = body.value;
      if (!text.trim()) {
        panel.replaceChildren();
        status.textContent = '输入正文后在这里预览。';
        return;
      }
      status.textContent = '更新预览中…';
      timer = setTimeout(async () => {
        const request = new AbortController();
        active = request;
        const timeout = setTimeout(() => request.abort(), 10000);
        try {
          const response = await fetch(room.dataset.room + '/note/preview', {
            method: 'POST', body: new URLSearchParams({body: text, csrf: csrf.value}),
            cache: 'no-store', redirect: 'error', signal: request.signal
          });
          if (!response.ok) throw new Error();
          const result = await response.json();
          if (active !== request || text !== body.value || page.hidden) return;
          // The notebook and timeline share the sanitized Markdown renderer.
          panel.innerHTML = result.html;
          window.renderCommunityMath?.(panel);
          status.textContent = '';
        } catch {
          if (active === request) status.textContent = '预览未更新，请检查网络后再试。';
        } finally {
          clearTimeout(timeout);
        }
      }, 350);
    }
    body.addEventListener('input', update);
    if (composing || !body.value.trim()) update();
    return update;
  }

  function notebook() {
    const form = editor;
    const {body, revision, draftKey, csrf} = form.elements;
    const preview = setupPreview(form, body, csrf);
    const manual = form.querySelector('[data-save-draft]');
    const status = form.querySelector('[data-draft-status]');
    const discard = form.querySelector('[data-discard-draft]');
    const merge = form.querySelector('[data-merge-check]');
    const notice = page.querySelector('[data-merge-notice]');
    let draftBase = form.dataset.base;
    let shared = form.querySelector('[data-note-source]').value;
    let pending = null, timer, changed = false, conflict = false, publishing = false;
    discard.hidden = !draftKey.value;
    if (!draftKey.value) status.textContent = '输入后自动暂存个人草稿';

    function needMerge(required) {
      notice.hidden = !required;
      if (required && preview) page.querySelector('.sn-latest').open = true;
      merge.closest('label').hidden = !required;
      merge.checked = false;
      merge.required = required;
    }

    async function save(action) {
      const text = body.value;
      const params = new URLSearchParams({
        action, csrf: csrf.value, draftKey: draftKey.value, base: draftBase, body: text
      });
      discard.disabled = true;
      status.textContent = action === 'draft' ? '正在暂存…' : '正在舍弃…';
      try {
        const response = await fetch(room.dataset.room + '/draft', {
          method:'POST', body: params, cache:'no-store', redirect:'error', signal: AbortSignal.timeout(10000)
        });
        if (response.status === 409) {
          conflict = true;
          status.textContent = '另一窗口已更新个人草稿。请复制这里的文字，刷新后核对。';
          return;
        }
        if (!response.ok) throw new Error();
        draftKey.value = (await response.json()).key;
        if (action === 'discard') {
          body.value = body.defaultValue = shared;
          draftBase = revision.value;
          needMerge(false);
          preview?.();
        }
        changed = action === 'draft' && body.value !== text;
        discard.hidden = !draftKey.value;
        status.textContent = draftKey.value ? '个人草稿已暂存 · 仅自己可见' : '已舍弃草稿';
      } catch {
        status.textContent = '操作未确认，请先复制文字，检查网络后重试。';
      } finally {
        discard.disabled = false;
        pending = null;
        if (body.value !== text && changed && !conflict) schedule();
      }
    }
    function schedule() {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (changed && !pending && !publishing && !conflict) pending = save('draft');
      }, 1200);
    }
    body.addEventListener('input', () => {
      changed = true;
      if (conflict) return;
      status.textContent = '等待暂存…';
      schedule();
    });
    if (manual) {
      manual.hidden = false;
      manual.addEventListener('click', () => {
        if (pending || publishing || conflict) return;
        clearTimeout(timer);
        pending = save('draft');
      });
    }
    discard.addEventListener('click', async () => {
      if (pending || conflict || !confirm('舍弃个人草稿，重新载入最新的共享笔记？')) return;
      clearTimeout(timer);
      body.readOnly = true;
      form.querySelector('.rs-tools').inert = true;
      pending = save('discard');
      await pending;
      body.readOnly = false;
      form.querySelector('.rs-tools').inert = false;
    });
    form.addEventListener('submit', async event => {
      if (conflict || pending) {
        event.preventDefault();
        clearTimeout(timer);
        if (pending) {
          await pending;
          if (!conflict && !publishing) form.requestSubmit(event.submitter);
        }
        return;
      }
      clearTimeout(timer);
      publishing = true;
    });
    window.addEventListener('beforeunload', event => {
      if ((!changed && !pending) || publishing || page.hidden) return;
      event.preventDefault();
      event.returnValue = true;
    });

    return (doc, latest) => {
      shared = doc.querySelector('[data-note-source]').value;
      revision.value = latest.dataset.revision;
      const dirty = merge.required || !!draftKey.value || changed || !!pending || body.value !== body.defaultValue;
      if (!dirty) {
        draftBase = revision.value;
        body.value = body.defaultValue = shared;
        preview?.();
      }
      needMerge(dirty);
    };
  }

  function recordEditor(form) {
    const {body, csrf} = form.elements;
    const error = form.querySelector('[data-record-error]');
    const count = form.querySelector('[data-length]');
    const controls = [...form.elements].filter(el => el.matches('select, button'));
    setupPreview(form, body, csrf);
    let publishing = false, saved = false;
    window.addEventListener('pageshow', event => {
      if (event.persisted && saved) location.reload();
    });
    function input() {
      count.textContent = body.value.length + ' / ' + body.maxLength;
      body.setCustomValidity(body.value && !body.value.trim() ? '请填写记录正文。' : '');
    }
    input();
    body.addEventListener('input', input);
    window.addEventListener('beforeunload', event => {
      if (!saved && !page.hidden && body.value !== body.defaultValue) {
        event.preventDefault();
        event.returnValue = true;
      }
    });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (publishing || page.hidden) return;
      publishing = true;
      error.hidden = true;
      const fields = new FormData(form);
      controls.forEach(el => { el.disabled = true; });
      body.readOnly = true;
      try {
        const response = await fetch(form.getAttribute('action'), {
          method:'POST', body:new URLSearchParams(fields), headers:{'X-Space-Entry':'1'},
          cache:'no-store', redirect:'error', signal:AbortSignal.timeout(15000)
        });
        const result = await response.json();
        if (!response.ok) {
          error.textContent = result.message || '发布未完成，请检查空间权限与内容。';
        } else {
          saved = true;
          location.assign(result.href);
          return;
        }
      } catch {
        error.textContent = room.hasAttribute('data-minutes') ? '保存未确认，文字已保留。请在新标签页核对会议纪要。' :
          '未收到发布确认。正文已保留在本页，请先到讨论与进展核对后再试。';
      } finally {
        if (!saved) {
          publishing = false;
          body.readOnly = false;
          controls.forEach(el => { el.disabled = false; });
          error.hidden = false;
          error.scrollIntoView({block:'nearest'});
        }
      }
    });
  }

  if (composing) recordEditor(editor);
  const syncEditor = editor && !composing ? notebook() : null;
  async function refresh() {
    const response = await fetch(location.pathname + location.search, {
      cache:'no-store', redirect:'error', signal: AbortSignal.timeout(10000)
    });
    if (activity && [401,403,404].includes(response.status)) {
      page.hidden = true;
      location.replace('/account/spaces');
      return;
    }
    if (!response.ok) throw new Error();
    const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
    const latest = doc.querySelector('[data-room]');
    if (!latest || latest.dataset.room !== room.dataset.room || page.hidden ||
        latest.closest('[data-private-owner]').dataset.privateOwner !== page.dataset.privateOwner) return;
    if (latest.dataset.revision !== room.dataset.revision) {
      const view = doc.querySelector('[data-note-view]');
      page.querySelector('[data-note-view]').replaceWith(view);
      window.renderCommunityMath?.(view);
      view.querySelectorAll('[data-problem-math]').forEach(el => window.renderArchiveProblemMath?.(el));
      syncEditor?.(doc, latest);
    }
    if (latest.dataset.latest !== room.dataset.latest || latest.dataset.total !== room.dataset.total) {
      const current = page.querySelector('#activity');
      const next = doc.querySelector('#activity');
      const fresh = [];
      next.querySelectorAll('[data-event-id]').forEach(item => {
        const old = current.querySelector('[data-event-id="' + item.dataset.eventId + '"]');
        if (old) item.replaceWith(old);
        else fresh.push(item);
      });
      current.replaceWith(next);
      if (activity) {
        fresh.forEach(el => window.renderCommunityMath?.(el));
        next.querySelectorAll('[data-problem-math]').forEach(el => window.renderArchiveProblemMath?.(el));
        room.dataset.total = latest.dataset.total;
      } else {
        fresh.forEach(el => window.renderArchiveProblemMath?.(el.querySelector('[data-problem-math]')));
      }
      room.dataset.latest = latest.dataset.latest;
    }
    if (room.hasAttribute('data-revision')) room.dataset.revision = latest.dataset.revision;
    room.querySelector('[data-sync-status]').textContent = '已同步组内更新';
  }

  let pending = false;
  async function check() {
    if (page.hidden || document.hidden || pending) return;
    pending = true;
    try {
      const url = page.dataset.privateSessionCheck + (activity ? '?panel=activity' : '');
      const response = await fetch(url, {cache:'no-store', credentials:'same-origin', signal:AbortSignal.timeout(10000)});
      if (response.redirected || [401,403,404].includes(response.status)) {
        page.hidden = true;
        location.replace('/account/spaces');
        return;
      }
      if (!response.ok) return;
      const data = await response.json();
      if (data.handle !== page.dataset.privateOwner) {
        page.hidden = true;
        location.replace('/account/spaces');
      } else if (room.hasAttribute('data-minutes')) {
        if (String(data.minutes) !== room.dataset.minutes || String(data.revision) !== room.dataset.meetingVersion) {
          if (!editor && !room.hasAttribute('data-history')) location.reload();
          else room.querySelector('[data-minutes-change]').hidden = false;
        }
      } else if ((room.hasAttribute('data-revision') && String(data.revision) !== room.dataset.revision) ||
                 (room.hasAttribute('data-latest') && String(data.latest) !== room.dataset.latest) ||
                 (activity && String(data.total) !== room.dataset.total)) {
        await refresh();
      }
    } catch { /* The existing private-session guard checks again on focus. */ }
    finally { pending = false; }
  }
  setInterval(check, 5000);
})();