(() => {
  let library, attempts = 0;
  document.querySelectorAll('[data-math-keyboard-panel]').forEach(panel => {
    const form = panel.closest('form');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    const editor = () => window.EditorVisual?.get(form);
    const opener = form.querySelector('[data-math-keyboard-open]');
    const container = panel.querySelector('[data-math-field-container]');
    const status = panel.querySelector('[data-math-keyboard-status]');
    const scratch = form.elements.mathScratch;
    const pending = form.querySelector('[data-math-pending-status]');
    let field;
    opener.hidden = false;
    function showPending() { pending.hidden = !scratch.value.trim(); }
    scratch.addEventListener('change', () => {
      if (field) field.value = scratch.value;
      showPending();
    });
    showPending();
    function close() {
      panel.hidden = true;
      if (window.mathVirtualKeyboard) window.mathVirtualKeyboard.hide();
    }
    opener.addEventListener('click', async () => {
      if (!editor()?.canCommand()) { status.textContent = '请返回源码编辑后使用数学键盘。'; return; }
      const menu = opener.closest('details');
      if (menu) menu.open = false;
      panel.hidden = false;
      status.textContent = '正在加载数学键盘…';
      try {
        if (!library) library = import('/static/vendor/mathlive/mathlive-module.js?attempt=' + attempts++);
        const module = await library;
        if (panel.hidden) return;
        module.MathfieldElement.fontsDirectory = '/static/vendor/mathlive/fonts';
        module.MathfieldElement.soundsDirectory = null;
        if (!field) {
          field = document.createElement('math-field');
          field.setAttribute('aria-label', '公式输入');
          field.mathVirtualKeyboardPolicy = 'manual';
          field.value = scratch.value;
          field.addEventListener('input', event => {
            scratch.value = field.value;
            showPending();
            if (!event.bubbles) scratch.dispatchEvent(new Event('input', {bubbles: true}));
          });
          container.append(field);
        }
        status.textContent = '公式会在插入时写入正文，原有内容不会丢失。';
        field.focus();
        window.mathVirtualKeyboard.show();
      } catch (_) {
        library = null;
        status.textContent = '数学键盘加载失败；仍可直接在正文中输入 LaTeX。';
      }
    });
    const focusEditor = () => { const current = editor(); if (current) current.focusActiveSurface(); else input.focus(); };
    panel.querySelector('[data-math-keyboard-close]').addEventListener('click', () => { close(); focusEditor(); });
    panel.querySelectorAll('[data-math-keyboard-insert]').forEach(button => button.addEventListener('click', () => {
      const latex = field && field.value;
      if (!latex || !latex.trim()) { status.textContent = '请先填写公式。'; return; }
      const block = button.dataset.mathKeyboardInsert === 'display';
      const caret = input.selectionDirection === 'backward' ? input.selectionStart : input.selectionEnd;
      if (!editor()?.replaceRange(block ? '$$\n' + latex + '\n$$' : '\\(' + latex + '\\)', caret, caret)) {
        status.textContent = '插入失败，公式仍保留在键盘中。';
        return;
      }
      field.value = '';
      scratch.value = '';
      showPending();
      scratch.dispatchEvent(new Event('input', {bubbles: true}));
      close();
    }));
    panel.addEventListener('keydown', event => {
      if (event.key === 'Escape') { close(); focusEditor(); }
    });
    form.addEventListener('editor-preview-open', close);
    form.addEventListener('editor-surface-change', close);
    form.addEventListener('submit', event => {
      if (event.defaultPrevented || !scratch.value.trim()) return;
      if (!window.confirm('数学键盘中还有未插入正文的公式。请先插入或另行保存，仍要发表当前正文吗？')) {
        event.preventDefault();
        const preview = form.querySelector('[data-preview-toggle]');
        if (preview && preview.getAttribute('aria-pressed') === 'true') preview.click();
        if (field) {
          panel.hidden = false;
          field.focus();
          if (window.mathVirtualKeyboard) window.mathVirtualKeyboard.show();
        } else {
          const menu = opener.closest('details');
          if (menu) menu.open = true;
          opener.focus();
        }
      }
    });
  });
})();
