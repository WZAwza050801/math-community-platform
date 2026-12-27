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
  if (room.hasAttribute('data-room')) setupEditor();

  function setupEditor() {
    const kind = page.querySelector('[data-entry-kind]');
    const paper = page.querySelector('[data-entry-paper]');
    if (paper) {
      const sync = () => { paper.hidden = kind.value !== 'paper'; };
      kind.addEventListener('change', sync);
      sync();
    }
    const editor = page.querySelector('[data-note-editor]');
    const tools = editor.querySelector('.rs-tools');
    const body = editor.elements.body;
    const formats = {
      bold: ['**', '加粗文字', '**'], italic: ['*', '斜体文字', '*'], heading: ['## ', '小标题', ''],
      formula: ['$$', 'x^2', '$$'], quote: ['> ', '引用文字', ''], code: ['`', '代码', '`']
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

  let pending = false;
  async function check() {
    if (page.hidden || document.hidden || pending) return;
    pending = true;
    try {
      const response = await fetch(page.dataset.privateSessionCheck, {cache:'no-store', credentials:'same-origin'});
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
      } else if (room.hasAttribute('data-room') &&
                 (String(data.revision) !== room.dataset.revision || String(data.latest) !== room.dataset.latest)) {
        room.querySelector('[data-room-update]').hidden = false;
      }
    } catch { /* The existing private-session guard checks again on focus. */ }
    finally { pending = false; }
  }
  setInterval(check, 8000);
})();