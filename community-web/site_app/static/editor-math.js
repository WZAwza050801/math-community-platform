(() => {
  const templates = {
    bold: ['**', '**'],
    italic: ['*', '*'],
    underline: ['[u]', '[/u]'],
    strike: ['~~', '~~'],
    replyview: ['[replyview]', '[/replyview]'],
    posteronly: ['[posteronly]', '[/posteronly]'],
    left: ['[align=left]', '[/align]'],
    center: ['[align=center]', '[/align]'],
    right: ['[align=right]', '[/align]'],
    link: ['[', '](https://)'],
    image: ['![图片](', ')'],
    video: ['[video]', '[/video]'],
    bili: ['[bili]', '[/bili]'],
    audio: ['[audio]', '[/audio]'],
    inline: ['\\(', '\\)'],
    display: ['$$\n', '\n$$'],
    fraction: ['\\(\\frac{', '}{b}\\)'],
    root: ['\\(\\sqrt{', '}\\)'],
    integral: ['\\(\\int_{a}^{b} ', '\\,dx\\)'],
    matrix: ['$$\n\\begin{pmatrix}\n', ' & b \\\\\nc & d\n\\end{pmatrix}\n$$'],
    cases: ['$$\n\\begin{cases}\n', ' & x > 0 \\\\\n0 & x \\le 0\n\\end{cases}\n$$'],
    aligned: ['$$\n\\begin{aligned}\n', ' &= b \\\\\n&= c\n\\end{aligned}\n$$']
  };
  document.querySelectorAll('[data-editor-math]').forEach(toolbar => {
    const input = toolbar.closest('form').querySelector('textarea[name="sourceMarkdown"]');
    const editor = window.EditorVisual?.get(toolbar.closest('form'));
    if (!editor) return;
    const menus = [...toolbar.querySelectorAll('.editor-tools-menu')];
    menus.forEach(menu => menu.addEventListener('toggle', () => {
      if (menu.open) menus.forEach(other => { if (other !== menu) other.open = false; });
    }));
    document.addEventListener('click', event => {
      if (!toolbar.contains(event.target)) menus.forEach(menu => { menu.open = false; });
    });
    toolbar.addEventListener('keydown', event => {
      if (event.key !== 'Escape') return;
      const menu = event.target.closest('.editor-tools-menu');
      if (menu && menu.open) {
        menu.open = false;
        menu.querySelector('summary').focus();
      }
    });
    function insert(template) {
      if (!editor.canCommand()) return;
      const start = input.selectionStart;
      const end = input.selectionEnd;
      const selected = input.value.slice(start, end);
      editor.replaceRange(template[0] + selected + template[1], start, end,
        {anchor: start + template[0].length, focus: start + template[0].length + selected.length});
    }
    function insertCode() {
      const selected = input.value.slice(input.selectionStart, input.selectionEnd);
      const runs = selected.match(/`+/g) || [];
      const length = runs.reduce((max, run) => Math.max(max, run.length + 1), selected.includes('\n') ? 3 : 1);
      const fence = '`'.repeat(length);
      const padding = selected.startsWith('`') || selected.endsWith('`') ? ' ' : '';
      const before = input.selectionStart > 0 && input.value[input.selectionStart - 1] !== '\n' ? '\n' : '';
      const after = input.selectionEnd < input.value.length && input.value[input.selectionEnd] !== '\n' ? '\n' : '';
      insert(selected.includes('\n') ? [before + fence + '\n', '\n' + fence + after] : [fence + padding, padding + fence]);
    }
    function insertTable() {
      const cursor = input.selectionDirection === 'backward' ? input.selectionStart : input.selectionEnd;
      const before = input.value.slice(0, cursor);
      const after = input.value.slice(cursor);
      const prefix = !before || before.endsWith('\n\n') ? '' : before.endsWith('\n') ? '\n' : '\n\n';
      const suffix = !after || after.startsWith('\n\n') ? '' : after.startsWith('\n') ? '\n' : '\n\n';
      const table = '| 项目 | 内容 |\n| --- | --- |\n| 项目 | 内容 |';
      editor.replaceRange(prefix + table + suffix, cursor, cursor,
        {anchor: cursor + prefix.length + 2, focus: cursor + prefix.length + 4});
    }
    const viewersInput = toolbar.querySelector('[data-viewers-input]');
    const viewersInsert = toolbar.querySelector('[data-viewers-insert]');
    const viewersStatus = toolbar.querySelector('[data-viewers-status]');
    function insertViewers() {
      if (!viewersInput || !viewersStatus || !editor.canCommand()) return;
      const handles = [...new Set(viewersInput.value.split(/[,，\s]+/).map(value => value.trim().toLowerCase()).filter(Boolean))];
      if (!handles.length) { viewersStatus.textContent = '请先填写至少一个用户名。'; return; }
      if (handles.some(handle => !/^[a-z0-9-]{3,32}$/.test(handle))) {
        viewersStatus.textContent = '用户名只能是小写字母、数字和连字符，长度 3 到 32。';
        return;
      }
      if (handles.length > 20) { viewersStatus.textContent = '一次最多指定 20 个用户。'; return; }
      insert(['[allowviewers=' + handles.join(',') + ']', '[/allowviewers]']);
      viewersInput.value = '';
      viewersStatus.textContent = '已插入，仅名单内用户可见。';
      const menu = toolbar.querySelector('[data-viewers-menu]');
      if (menu) menu.open = false;
    }
    viewersInput?.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); insertViewers(); }
    });
    toolbar.addEventListener('mousedown', event => {
      if (event.target.closest('button')) event.preventDefault();
    });
    toolbar.addEventListener('click', event => {
      const history = event.target.closest('[data-editor-history]');
      if (history) {
        const field = document.activeElement?.closest('math-field');
        if (field && typeof field.executeCommand === 'function') field.executeCommand(history.dataset.editorHistory);
        else editor[history.dataset.editorHistory]();
        return;
      }
      const button = event.target.closest('[data-math-template]');
      if (button) {
        const template = templates[button.dataset.mathTemplate];
        if (button.dataset.mathTemplate === 'code') insertCode();
        else if (button.dataset.mathTemplate === 'table') insertTable();
        else if (template) insert(template);
        else return;
        const menu = button.closest('.editor-tools-menu');
        if (menu) menu.open = false;
        return;
      }
      if (event.target.closest('[data-viewers-insert]')) insertViewers();
    });
    toolbar.addEventListener('change', event => {
      const select = event.target;
      if (select.matches('[data-editor-size]') && /^(12|14|16|18|24|32)$/.test(select.value)) {
        insert(['[size=' + select.value + ']', '[/size]']);
      } else if (select.matches('[data-editor-color]') && /^#[0-9a-f]{6}$/i.test(select.value)) {
        insert(['[color=' + select.value + ']', '[/color]']);
      } else return;
      select.value = '';
      const menu = select.closest('.editor-tools-menu');
      if (menu) menu.open = false;
    });
  });
})();
