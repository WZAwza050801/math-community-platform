(() => {
  const root = document.querySelector('.nb');
  if (!root) return;
  const find = selector => root.querySelector(selector);
  const search = find('#notelist input');
  const rows = [...root.querySelectorAll('#notelist nav a')];
  search.hidden = !rows.length;
  search.addEventListener('input', () => {
    const query = search.value.trim().toLowerCase();
    for (const row of rows) {
      row.hidden = !(row.querySelector('strong').textContent + ' ' + row.dataset.uid).toLowerCase().includes(query);
    }
    find('#notelist [role=status]').hidden = rows.some(row => !row.hidden);
  });
  for (const li of root.querySelectorAll('.nb-preview li')) {
    const first = li.firstChild;
    if (first?.nodeType !== Node.TEXT_NODE || !/^\[[ xX]\] /.test(first.data)) continue;
    first.data = (first.data[1] === ' ' ? '☐　' : '☑　') + first.data.slice(4);
    li.classList.add('nb-task');
  }

  const sheet = find('#notebook');
  const form = find('[data-notebook-form]');
  const endpoint = form.getAttribute('action');
  const title = form.elements.subject;
  const body = form.elements.body;
  const revision = form.elements.expectedRevision;
  const submit = form.querySelector('[type=submit]');
  const status = find('.nb-status');
  const conflict = find('.nb-conflict');
  const edit = find('[data-edit]');
  const tools = find('.nb-tools');
  const value = () => JSON.stringify([title.value, body.value]);
  let saved = value(), timer, busy = false, leaving = false;
  let paused = !conflict.hidden || form.hasAttribute('data-editing');
  let dirty = paused || (!revision && !!body.value);

  function state(label, warning = false) {
    status.textContent = label;
    status.toggleAttribute('data-warning', warning);
  }

  function startEditing() {
    if (!edit) return;
    edit.hidden = true;
    find('[data-heading]').hidden = true;
    find('.nb-preview').hidden = true;
    find('.nb-settings').hidden = true;
    find('.nb-foot').hidden = true;
    find('.nb-subject').hidden = false;
    find('.nb-edit').hidden = false;
    body.focus();
  }

  if (edit && !paused) {
    edit.hidden = false;
    find('.nb-subject').hidden = true;
    find('.nb-edit').hidden = true;
    edit.addEventListener('click', startEditing);
  } else if (edit) {
    find('.nb-settings').hidden = true;
    find('.nb-foot').hidden = true;
    find('[data-heading]').hidden = true;
    find('.nb-preview').hidden = true;
  }

  function changed() {
    clearTimeout(timer);
    dirty = paused || saved !== value();
    if (!dirty) {
      state(revision ? '已保存' : '新建笔记');
      return;
    }
    state(paused ? '请核对后手动保存' : '尚未保存');
    if (revision && !paused && !busy && body.value.trim()) timer = setTimeout(save, 1100);
  }

  async function save() {
    if (!dirty || busy || paused || leaving || root.hidden) return;
    const snapshot = value();
    const data = new FormData(form);
    data.set('autosave', '1');
    busy = submit.disabled = true;
    state('正在保存…');
    const control = new AbortController();
    const timeout = setTimeout(() => control.abort(), 15000);
    try {
      const response = await fetch(endpoint, {method: 'POST', body: data, signal: control.signal,
        credentials: 'same-origin', cache: 'no-store', redirect: 'error'});
      const result = await response.json();
      if (response.status === 409 && typeof result.body === 'string') {
        paused = true;
        revision.value = result.revision;
        conflict.querySelector('pre').textContent = result.body;
        conflict.hidden = false;
        state('保存冲突', true);
        return;
      }
      if (!response.ok || result.revision !== Number(revision.value) + 1) {
        state(result.message || '未保存，请检查账号或网络。', true);
        return;
      }
      sheet.dataset.revision = revision.value = result.revision;
      saved = snapshot;
      dirty = value() !== saved;
      if (!dirty) {
        state('已自动保存');
        const current = find('#notelist [aria-current] strong');
        if (current) current.textContent = title.value.trim() || body.value.trim().split('\n')[0].slice(0, 80);
        title.defaultValue = title.value;
        body.defaultValue = body.value;
      }
    } catch (_) {
      state('保存未确认，请保留内容后重试。', true);
    } finally {
      clearTimeout(timeout);
      busy = submit.disabled = false;
      if (!paused && value() !== snapshot) changed();
    }
  }
  form.addEventListener('input', changed);
  form.addEventListener('submit', event => {
    if (busy) { event.preventDefault(); return; }
    leaving = true;
    clearTimeout(timer);
    if (revision && !dirty) {
      event.preventDefault();
      if (location.pathname === endpoint) location.reload();
      else location.assign(endpoint + '#notebook');
    }
  });
  window.addEventListener('beforeunload', event => {
    if (!leaving && (dirty || busy)) {
      event.preventDefault();
      event.returnValue = true;
    }
  });
  window.addEventListener('pageshow', () => { leaving = false; });
  tools.hidden = false;
  const formats = {
    bold: ['**', '加粗文字', '**'], italic: ['*', '斜体文字', '*'], heading: ['## ', '小标题', ''],
    formula: ['$$', 'x^2', '$$'], task: ['- [ ] ', '待办事项', ''], code: ['`', '代码', '`'],
    quote: ['> ', '引用文字', ''], image: ['![图片](', 'https://', ')'], link: ['[链接](', 'https://', ')']
  };
  tools.addEventListener('click', event => {
    const key = event.target.closest('button')?.dataset.format;
    if (!key) return;
    if (edit && !edit.hidden) startEditing();
    const start = body.selectionStart, end = body.selectionEnd;
    let [before, sample, after] = formats[key];
    const text = body.value.slice(start, end) || sample;
    if (['heading', 'formula', 'quote', 'task'].includes(key) && start && body.value[start - 1] !== '\n') {
      before = '\n\n' + before;
    }
    body.setRangeText(before + text + after, start, end);
    body.focus();
    body.setSelectionRange(start + before.length, start + before.length + text.length);
    changed();
  });
})();
